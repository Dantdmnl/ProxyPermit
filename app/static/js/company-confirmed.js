'use strict';

// Runs in the small window that the identity provider returns to.
(() => {
    const { result } = document.querySelector('main').dataset;
    const channel = new BroadcastChannel('proxypermit-company');
    channel.postMessage(result);
    channel.close();
    if (result === 'confirmed') window.close();
})();
