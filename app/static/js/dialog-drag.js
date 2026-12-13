'use strict';

// Lets modal dialogs be moved by their header on wide screens. Dialogs reopen centered.
(function () {
    const wide = window.matchMedia('(min-width: 721px)');
    const margin = 8;
    const keyStep = { ArrowUp: [0, -24], ArrowDown: [0, 24], ArrowLeft: [-24, 0], ArrowRight: [24, 0] };
    const interactive = 'button, a, input, select, textarea, label, summary, [role="button"], [contenteditable]';

    function offset(dialog) {
        return { x: Number(dialog.dataset.dragX) || 0, y: Number(dialog.dataset.dragY) || 0 };
    }

    function place(dialog, x, y) {
        const current = offset(dialog);
        const rect = dialog.getBoundingClientRect();
        const left = rect.left - current.x;
        const top = rect.top - current.y;
        const header = dialog.querySelector('[data-drag-handle]');
        const visible = header ? header.getBoundingClientRect().height : 48;
        // Keep the dialog on screen; when it is larger than the viewport, keep its top-left visible.
        const minX = margin - left;
        const maxX = Math.max(minX, window.innerWidth - margin - left - rect.width);
        const minY = margin - top;
        const maxY = Math.max(minY, window.innerHeight - margin - top - Math.max(visible, Math.min(rect.height, window.innerHeight)));
        x = Math.round(Math.min(maxX, Math.max(minX, x)));
        y = Math.round(Math.min(maxY, Math.max(minY, y)));
        dialog.dataset.dragX = String(x);
        dialog.dataset.dragY = String(y);
        dialog.style.translate = x || y ? `${x}px ${y}px` : '';
    }

    function reset(dialog) {
        delete dialog.dataset.dragX;
        delete dialog.dataset.dragY;
        dialog.style.translate = '';
    }

    function enable(dialog) {
        const header = dialog.querySelector('.workspace-dialog-header, .rule-dialog-header');
        if (!header || header.hasAttribute('data-drag-handle')) return;
        header.setAttribute('data-drag-handle', '');
        let start = null;

        header.addEventListener('pointerdown', event => {
            if (!wide.matches || event.button !== 0 || event.target.closest(interactive)
                || dialog.classList.contains('is-docked')) return;
            const current = offset(dialog);
            start = { pointer: event.pointerId, x: event.clientX - current.x, y: event.clientY - current.y };
            header.setPointerCapture(event.pointerId);
            dialog.classList.add('is-dragging');
            event.preventDefault();
        });
        header.addEventListener('pointermove', event => {
            if (start && event.pointerId === start.pointer) place(dialog, event.clientX - start.x, event.clientY - start.y);
        });
        const stop = event => {
            if (!start || event.pointerId !== start.pointer) return;
            start = null;
            dialog.classList.remove('is-dragging');
        };
        header.addEventListener('pointerup', stop);
        header.addEventListener('pointercancel', stop);
        header.addEventListener('dblclick', event => {
            if (!event.target.closest(interactive) && !dialog.classList.contains('is-docked')) reset(dialog);
        });
        dialog.addEventListener('close', () => reset(dialog));
        dialog.addEventListener('workspace-dialog-resized', () => {
            if (wide.matches && dialog.dataset.dragX) place(dialog, offset(dialog).x, offset(dialog).y);
        });
        // Keyboard alternative: Alt+Shift+arrow keys move the window, Alt+Shift+Home recenters it.
        dialog.setAttribute('aria-keyshortcuts', 'Alt+Shift+ArrowUp Alt+Shift+ArrowDown Alt+Shift+ArrowLeft Alt+Shift+ArrowRight Alt+Shift+Home');
        dialog.addEventListener('keydown', event => {
            if (!event.altKey || !event.shiftKey || event.ctrlKey || event.metaKey
                || !wide.matches || dialog.classList.contains('is-docked')) return;
            const step = keyStep[event.key];
            if (!step && event.key !== 'Home') return;
            event.preventDefault();
            if (event.key === 'Home') {
                reset(dialog);
                return;
            }
            const current = offset(dialog);
            place(dialog, current.x + step[0], current.y + step[1]);
        });
    }

    function init() {
        const dialogs = document.querySelectorAll('dialog.workspace-dialog, dialog.rule-dialog');
        dialogs.forEach(enable);
        window.addEventListener('resize', () => dialogs.forEach(dialog => {
            if (!dialog.open || !dialog.dataset.dragX) return;
            if (wide.matches) {
                const current = offset(dialog);
                place(dialog, current.x, current.y);
            } else {
                reset(dialog);
            }
        }));
    }

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
}());
