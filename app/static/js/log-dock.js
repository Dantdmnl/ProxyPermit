'use strict';

// Runs right after the log window's markup: a docked window that was open on the previous
// page is in place before the page is first shown. live-logs.js then restores its contents.
(() => {
    try {
        if (sessionStorage.getItem('proxypermit-log-dock-open') !== 'true'
            || localStorage.getItem('proxypermit-log-docked') !== 'true'
            || !window.matchMedia('(min-width: 721px)').matches) return;
        const height = Math.min(80, Math.max(20, Math.round(Number(localStorage.getItem('proxypermit-log-dock-height')) || 40)));
        document.documentElement.style.setProperty('--log-dock-height', height + 'dvh');
        document.documentElement.classList.add('logs-docked');
        const dialog = document.getElementById('loggingModal');
        dialog.classList.add('is-docked');
        // Unlike show(), the attribute does not move the focus away from the page.
        dialog.setAttribute('open', '');
    } catch { /* Storage is optional; the window then starts closed. */ }
})();
