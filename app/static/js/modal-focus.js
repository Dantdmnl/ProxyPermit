'use strict';
// The older windows of this page are not <dialog> elements. Keep the keyboard and screen reader inside
// the open one, and go back afterwards to the button that opened it.
(() => {
    const opened = [], hidden = new Set();
    let last = null; // A window can take the focus itself before this file hears that it opened.
    document.addEventListener('focusin', event => { if (!opened.length && !event.target.closest('.modal')) last = event.target; });
    function update() {
        const top = opened.at(-1)?.modal;
        for (const element of [...document.body.children, ...hidden]) {
            const behind = Boolean(top) && element !== top && !element.matches('dialog, script, [popover], .toast-container');
            if (behind && !element.inert) { element.inert = true; hidden.add(element); }
            else if (!behind && hidden.delete(element)) element.inert = false;
        }
    }
    function changed(modal) {
        const index = opened.findIndex(item => item.modal === modal), shown = modal.classList.contains('show');
        if (shown === index >= 0) return;
        if (shown) {
            opened.push({ modal, from: modal.contains(document.activeElement) ? last : document.activeElement });
            update();
            const field = [...modal.querySelectorAll('input:not([type=hidden]), select, textarea')].find(item => !item.disabled && item.offsetParent);
            // On a phone, a field in focus would open the keyboard over the window.
            if (!modal.contains(document.activeElement)) (field && matchMedia('(pointer: fine)').matches ? field : modal).focus();
        } else {
            const [{ from }] = opened.splice(index, 1);
            update();
            if (from?.isConnected && (document.activeElement === document.body || modal.contains(document.activeElement))) from.focus({ preventScroll: true });
        }
    }
    for (const modal of document.querySelectorAll('.modal[role=dialog]')) {
        new MutationObserver(() => changed(modal)).observe(modal, { attributes: true, attributeFilter: ['class'] });
    }
})();
