'use strict';

// Forms ask for the password only when they are ready to be saved.
// withPassword runs the action with the password and code. After a wrong password the window stays open;
// any other result closes it. The promise gives the result of the action, or null after Cancel.
const withPassword = (() => {
    const dialog = document.getElementById('confirmPassword');
    if (!dialog) return () => Promise.resolve(null);
    const form = document.getElementById('confirmPasswordForm'), message = document.getElementById('confirmPasswordError');
    const submit = form.querySelector('[type=submit]'), label = submit.textContent, { password, otp } = form.elements;
    let waiting = null, busy = false;

    function finish(settle) {
        const current = waiting;
        waiting = null;
        dialog.close();
        if (current) settle(current);
    }
    protectDialogDismiss(dialog, [document.getElementById('confirmPasswordCancel')], () => false, () => busy);
    dialog.addEventListener('close', () => {
        form.reset();
        message.textContent = '';
        if (waiting && !dialog.open) finish(({ resolve }) => resolve(null));
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy || !waiting) return;
        busy = submit.disabled = true;
        form.setAttribute('aria-busy', 'true');
        submit.textContent = I18n.t('Bezig...');
        message.textContent = '';
        try {
            const result = await waiting.action({ password: password.value, otp: otp?.value || '' });
            busy = false;
            finish(({ resolve }) => resolve(result));
        } catch (error) {
            busy = false;
            // 401: wrong password or code. 429: too many attempts.
            if ([401, 429].includes(error.status)) {
                message.textContent = error.message;
                form.reset();
                password.focus();
            } else finish(({ reject }) => reject(error));
        } finally {
            submit.disabled = false;
            submit.textContent = label;
            form.removeAttribute('aria-busy');
        }
    });
    return (subject, action) => new Promise((resolve, reject) => {
        waiting = { action, resolve, reject };
        document.getElementById('confirmPasswordSubject').textContent = I18n.msg`Needed to save: ${subject}`;
        dialog.showModal();
        password.focus();
    });
})();
