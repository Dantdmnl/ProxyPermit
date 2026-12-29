'use strict';
// Text that only screen readers read, from an element with role="status" and the class sr-only.
// They read every change on the screen, so a result that appears in steps would be read several times.
// This says it once, after the person has stopped typing.
window.spokenBy = element => {
    let timer;
    return (text = '', wait = 100) => {
        clearTimeout(timer);
        element.textContent = '';
        if (!text) return;
        timer = setTimeout(() => {
            element.textContent = text;
            // Do not leave a second copy of the text on the page.
            timer = setTimeout(() => { element.textContent = ''; }, 10000);
        }, wait);
    };
};
// For a status that refreshes by itself: writing the same text again counts as a change, and would be read every time.
window.setStatusText = (element, text) => { if (element.textContent !== text) element.textContent = text; };
