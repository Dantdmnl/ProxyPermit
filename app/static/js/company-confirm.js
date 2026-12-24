'use strict';

// Someone with a company account has no password here. Where a form asks for the
// current password, a fresh sign-in in a small window replaces it.
(() => {
    if (!document.querySelector('meta[name="company-user"]')) return;
    const { t } = I18n;
    const VALID = 4 * 60 * 1000; // The server accepts a confirmation for five minutes.
    let confirmed = 0, waiting = null;

    const fields = [...document.querySelectorAll('input[autocomplete="current-password"]')];
    for (const input of fields) {
        const label = input.closest('label') || input.closest('.form-group') || input;
        const note = document.createElement('p');
        note.className = 'company-confirm-note';
        note.textContent = t('You confirm this with a new sign-in to your company account.');
        note.setAttribute('role', 'status');
        label.after(note);
        label.classList.add('company-replaced');
        input.required = false;
        // Dialogs make the field required again each time they open.
        new MutationObserver(() => { if (input.required) input.required = false; }).observe(input, { attributeFilter: ['required'] });
    }
    const noteOf = form => form.querySelector('.company-confirm-note');
    const say = (form, text, state = '') => { const note = noteOf(form); note.textContent = text; note.dataset.state = state; };

    new BroadcastChannel('proxypermit-company').addEventListener('message', event => {
        if (!waiting) return;
        const { form, submitter } = waiting;
        waiting = null;
        if (event.data !== 'confirmed') {
            say(form, t('Your company account was not confirmed. Try again.'), 'error');
            return;
        }
        confirmed = Date.now();
        say(form, t('Confirmed with your company account.'), 'success');
        if (submitter?.isConnected) form.requestSubmit(submitter);
        else form.requestSubmit();
    });

    document.addEventListener('submit', event => {
        const form = event.target, note = noteOf(form);
        if (!note || !note.offsetParent || event.submitter?.value === 'cancel' || event.submitter?.formNoValidate || Date.now() - confirmed < VALID) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        waiting = { form, submitter: event.submitter };
        const opened = window.open('/auth/company/start?confirm=1', 'proxypermit-company', 'popup,width=520,height=680');
        say(form, opened ? t('Sign in to your company account in the new window.')
            : t('The browser blocked the sign-in window. Allow pop-ups for this address and try again.'), opened ? '' : 'error');
    }, true);
})();
