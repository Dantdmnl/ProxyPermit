'use strict';

// House style under Settings: name, accent colour and logo. The server derives the readable colours.
(() => {
    const form = document.getElementById('brandingForm');
    if (!form) return;
    const find = id => document.getElementById(id);
    const { name, accent, picker, plate } = form.elements;
    const file = find('brandingFile');
    const message = find('brandingMessage');
    const picture = find('brandingLogo');
    const remove = find('brandingRemove');
    const save = find('brandingSave');
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    const LIMIT = 256 * 1024;
    let logo; // undefined keeps the saved logo, null removes it
    let timer, request = 0;

    const say = (text = '', state = '') => { message.textContent = text; message.dataset.state = state; };
    const color = () => accent.value.trim().toLowerCase();
    const valid = () => /^(#[0-9a-f]{6})?$/.test(color());

    async function preview() {
        const current = ++request;
        accent.setCustomValidity(valid() ? '' : I18n.t('Enter a colour as # and six digits, for example #1a5fb4.'));
        if (!valid()) return;
        if (color()) picker.value = color();
        const response = await fetch('/api/settings/branding/colors?accent=' + encodeURIComponent(color()), { credentials: 'same-origin' }).catch(() => null);
        if (!response?.ok || current !== request) return;
        const colors = await response.json();
        if (current !== request) return;
        for (const key of ['light', 'dark']) find('brandingSample-' + key).style.setProperty('--sample', colors[key]);
        find('brandingAdjusted').hidden = !colors.adjusted;
    }

    function show(source) {
        picture.src = source || picture.dataset.default;
        picture.classList.toggle('brand-plate', plate.checked && Boolean(source));
        remove.hidden = !source;
        plate.closest('label').hidden = !source;
    }
    let source = picture.dataset.logo;

    accent.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(preview, 150); });
    picker.addEventListener('input', () => { accent.value = picker.value; clearTimeout(timer); timer = setTimeout(preview, 150); });
    find('brandingDefaultColor').addEventListener('click', () => { accent.value = ''; picker.value = picker.defaultValue; preview(); });
    plate.addEventListener('change', () => show(source));
    remove.addEventListener('click', () => { logo = null; source = ''; file.value = ''; show(source); find('brandingChoose').focus(); });
    find('brandingChoose').addEventListener('click', () => file.click());
    file.addEventListener('change', () => {
        const chosen = file.files[0];
        if (!chosen) return;
        if (chosen.size > LIMIT) { say(I18n.t('The logo may be at most 256 KB.'), 'error'); file.value = ''; return; }
        const reader = new FileReader();
        reader.addEventListener('load', () => {
            source = reader.result;
            logo = source.slice(source.indexOf(',') + 1);
            say();
            show(source);
        });
        reader.readAsDataURL(chosen);
    });

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        save.disabled = true;
        say(I18n.t('Opslaan…'));
        try {
            const response = await fetch('/api/settings/branding', {
                method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
                body: JSON.stringify({ name: name.value, accent: color(), plate: plate.checked, revision: form.dataset.revision, ...(logo === undefined ? {} : { logo }) })
            });
            const data = await response.json().catch(() => null);
            if (!response.ok) throw new Error(I18n.t(data?.error || 'The house style could not be saved. Review the system log.'));
            location.reload();
        } catch (error) {
            say(error.message, 'error');
            save.disabled = false;
        }
    });

    show(source);
    preview();
})();
