'use strict';

(() => {
    const dialog = document.getElementById('accountDialog');
    if (!dialog) return;
    const $ = id => document.getElementById(id);
    const form = $('accountForm');
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    const hasFactor = dialog.dataset.mfa === 'true';
    const closeButtons = [...dialog.querySelectorAll('[data-close-account]')];
    let action, target, busy = false;

    function field(group, id, visible) {
        $(group).hidden = !visible;
        $(id).required = visible;
    }

    document.querySelectorAll('[data-action]').forEach(button => button.addEventListener('click', () => {
        action = button.dataset.action;
        target = button.dataset.username;
        $('accountRoleGroup').hidden = !['create', 'role'].includes(action);
        form.reset();
        $('accountRole').value = button.dataset.role || 'monitor'; // The present role; reset chooses the first one.
        $('accountError').textContent = '';
        $('accountDialogTitle').textContent = button.textContent.trim();
        $('accountTarget').hidden = !target;
        $('accountTarget').textContent = target || '';
        field('accountNameGroup', 'accountName', action === 'create');
        field('newPasswordGroup', 'newAccountPassword', action === 'create' || action === 'password');
        // A form with choices asks for the password after them, in a window of its own.
        const later = ['create', 'role'].includes(action);
        field('currentPasswordGroup', 'currentAccountPassword', !later);
        field('accountOtpGroup', 'accountOtp', hasFactor && !later);
        $('enrollGroup').hidden = true;
        dialog.showModal();
        $({ create: 'accountName', role: 'accountRole' }[action] || 'currentAccountPassword').focus();
    }));
    protectDialogDismiss(dialog, closeButtons, () =>
        action === 'totp-confirm' || [...form.querySelectorAll('input:not([readonly])')].some(input => input.value), () => busy);
    dialog.addEventListener('close', () => {
        if (dialog.open) return;
        form.reset();
        $('enrollmentQr').removeAttribute('src');
    });

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        $('accountSubmit').disabled = true;
        closeButtons.forEach(button => { button.disabled = true; });
        $('accountError').textContent = '';
        try {
            const send = async proof => {
                const response = await fetch('/api/settings/accounts', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
                    body: JSON.stringify({
                        action, role: $('accountRole').value, username: target || $('accountName').value.trim(),
                        newPassword: $('newAccountPassword').value, code: proof.otp, ...proof
                    })
                });
                const data = await response.json();
                if (!response.ok) throw Object.assign(new Error(I18n.t(data.error || 'Onbekende fout')), { status: response.status });
                return data;
            };
            const result = await (['create', 'role'].includes(action) ? withPassword($('accountDialogTitle').textContent, send)
                : send({ password: $('currentAccountPassword').value, otp: $('accountOtp').value.trim() }));
            if (!result) return;
            if (action === 'totp-start') {
                action = 'totp-confirm';
                $('currentAccountPassword').value = '';
                field('currentPasswordGroup', 'currentAccountPassword', false);
                field('accountOtpGroup', 'accountOtp', true);
                $('enrollmentSecret').value = result.secret;
                $('enrollmentQr').src = result.qr;
                $('enrollGroup').hidden = false;
                $('enrollmentSecret').focus();
                $('enrollmentSecret').select();
            } else {
                window.location.reload();
            }
        } catch (error) {
            $('accountError').textContent = error.message;
        } finally {
            busy = false;
            $('accountSubmit').disabled = false;
            closeButtons.forEach(button => { button.disabled = false; });
        }
    });
})();
