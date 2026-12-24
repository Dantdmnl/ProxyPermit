'use strict';

// A RADIUS server checks the password of this person, perhaps after approval on a phone.
// Requests get that much longer, so that the page still sees the result.
(() => {
    const extra = Number(document.querySelector('meta[name="radius-wait"]')?.content) * 1000;
    if (!extra) return;
    const timeout = AbortSignal.timeout.bind(AbortSignal);
    AbortSignal.timeout = milliseconds => timeout(milliseconds + extra);
})();
