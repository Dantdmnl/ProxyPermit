'use strict';

// House style under Settings: name, accent colour, logo and a text for the sign-in page. The server derives the readable colours.
(() => {
    const form = document.getElementById('brandingForm');
    if (!form) return;
    const find = id => document.getElementById(id);
    const { name, accent, picker, plate, showName, message: text } = form.elements;
    const file = find('brandingFile');
    const message = find('brandingMessage');
    const mocks = find('brandingMocks');
    const remove = find('brandingRemove');
    const save = find('brandingSave');
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    const LIMIT = 256 * 1024, SOURCE_LIMIT = 10 * 1024 * 1024, WIDTH = 720, HEIGHT = 360;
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
        for (const key of ['light', 'dark']) mocks.querySelector(`[data-theme-sample="${key}"]`).style.setProperty('--sample', colors[key]);
        mocks.style.setProperty('--mock-nav', colors.navigation);
        mocks.style.setProperty('--mock-mark', colors.dark);
        find('brandingAdjusted').hidden = !colors.adjusted;
    }

    let source = mocks.dataset.logo;
    let wide = mocks.dataset.wide === 'true';

    function show() {
        const own = Boolean(source);
        mocks.dataset.size = own ? form.elements.size.value : 'small';
        for (const brand of mocks.querySelectorAll('.mock-brand')) {
            const picture = brand.querySelector('img');
            const wanted = source || mocks.dataset.default;
            if (picture.getAttribute('src') !== wanted) picture.src = wanted;
            picture.classList.toggle('brand-plate', plate.checked && own);
            brand.classList.toggle('logo-only', own && !showName.checked);
            brand.classList.toggle('logo-row', own && (mocks.dataset.size !== 'small' || (wide && showName.checked)));
        }
        for (const label of mocks.querySelectorAll('[data-mock="name"]')) label.textContent = name.value.trim() || 'ProxyPermit';
        for (const label of mocks.querySelectorAll('[data-mock="message"]')) label.textContent = text.value.trim();
        remove.hidden = !own;
        find('brandingLogoOptions').hidden = !own;
    }

    const read = (blob, method) => new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.addEventListener('load', () => resolve(reader.result));
        reader.addEventListener('error', () => reject(reader.error));
        reader[method](blob);
    });

    async function open(address) {
        const image = new Image();
        image.src = address;
        await image.decode();
        return image;
    }

    // An SVG is drawn here and only the resulting pixels are sent. Browsers run no scripts in an image.
    async function vector(chosen) {
        const root = new DOMParser().parseFromString(await chosen.text(), 'image/svg+xml').documentElement;
        if (root.localName !== 'svg') throw new Error('Not an SVG');
        const box = (root.getAttribute('viewBox') || '').trim().split(/[\s,]+/).map(Number);
        const sides = box.length === 4 && box[2] > 0 && box[3] > 0 ? box.slice(2)
            : ['width', 'height'].map(side => parseFloat(root.getAttribute(side)) || 300);
        const scale = Math.min(WIDTH * 2 / sides[0], HEIGHT * 2 / sides[1]);
        if (box.length !== 4) root.setAttribute('viewBox', `0 0 ${sides[0]} ${sides[1]}`);
        root.setAttribute('width', Math.max(1, Math.round(sides[0] * scale)));
        root.setAttribute('height', Math.max(1, Math.round(sides[1] * scale)));
        return open(await read(new Blob([new XMLSerializer().serializeToString(root)], { type: 'image/svg+xml' }), 'readAsDataURL'));
    }

    function draw(image, area, scale) {
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(area.width * scale));
        canvas.height = Math.max(1, Math.round(area.height * scale));
        const context = canvas.getContext('2d', { willReadFrequently: true });
        context.imageSmoothingQuality = 'high';
        context.drawImage(image, area.x, area.y, area.width, area.height, 0, 0, canvas.width, canvas.height);
        return canvas;
    }

    /** The part of the image that is not transparent, in pixels of the image. */
    function visible(image) {
        const whole = { x: 0, y: 0, width: image.naturalWidth, height: image.naturalHeight };
        const scale = Math.min(1, 1000 / Math.max(whole.width, whole.height));
        const canvas = draw(image, whole, scale);
        const { data, width, height } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
        let left = width, top = height, right = -1, bottom = -1;
        for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) {
            if (data[(y * width + x) * 4 + 3] < 9) continue;
            left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); bottom = Math.max(bottom, y);
        }
        if (right < 0) return null;
        const x = Math.floor(left / scale), y = Math.floor(top / scale);
        return { x, y, width: Math.min(whole.width, Math.ceil((right + 1) / scale)) - x, height: Math.min(whole.height, Math.ceil((bottom + 1) / scale)) - y };
    }

    /** The chosen file, or a copy without empty edges that is small enough. */
    async function prepare(chosen) {
        const svg = chosen.type === 'image/svg+xml' || /\.svg$/i.test(chosen.name);
        const original = svg ? null : await read(chosen, 'readAsDataURL');
        const image = svg ? await vector(chosen) : await open(original);
        const area = visible(image);
        if (!area) throw new Error('Empty image');
        const trimmed = area.width < image.naturalWidth * 0.97 || area.height < image.naturalHeight * 0.97;
        const ratio = area.width / area.height;
        let address = original;
        if (svg || trimmed || chosen.size > LIMIT || Math.max(image.naturalWidth, image.naturalHeight) > 4096) {
            let scale = Math.min(1, WIDTH / area.width, HEIGHT / area.height);
            do {
                address = draw(image, area, scale).toDataURL('image/png');
                scale *= 0.75;
            } while (address.length * 0.75 > LIMIT);
        }
        return { address, ratio };
    }

    accent.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(preview, 150); });
    picker.addEventListener('input', () => { accent.value = picker.value; clearTimeout(timer); timer = setTimeout(preview, 150); });
    find('brandingDefaultColor').addEventListener('click', () => { accent.value = ''; picker.value = picker.defaultValue; preview(); });
    for (const event of ['input', 'change']) form.addEventListener(event, show);
    remove.addEventListener('click', () => { logo = null; source = ''; file.value = ''; show(); find('brandingChoose').focus(); });
    find('brandingChoose').addEventListener('click', () => file.click());
    file.addEventListener('change', async () => {
        const chosen = file.files[0];
        file.value = '';
        if (!chosen) return;
        if (chosen.size > SOURCE_LIMIT) { say(I18n.t('Choose an image of at most 10 MB.'), 'error'); return; }
        try {
            const { address, ratio } = await prepare(chosen);
            source = address;
            logo = source.slice(source.indexOf(',') + 1);
            wide = ratio > 1.7;
            showName.checked = !wide; // A wide logo usually contains the name already.
            say();
            show();
        } catch {
            say(I18n.t('This image could not be read. Use a PNG, JPEG, WebP or SVG image.'), 'error');
        }
    });

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        save.disabled = true;
        say(I18n.t('Opslaan…'));
        try {
            const response = await fetch('/api/settings/branding', {
                method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
                body: JSON.stringify({ name: name.value, accent: color(), plate: plate.checked, size: form.elements.size.value,
                    showName: showName.checked, message: text.value, revision: form.dataset.revision, ...(logo === undefined ? {} : { logo }) })
            });
            const data = await response.json().catch(() => null);
            if (!response.ok) throw new Error(I18n.t(data?.error || 'The house style could not be saved. Review the system log.'));
            location.reload();
        } catch (error) {
            say(error.message, 'error');
            save.disabled = false;
        }
    });

    show();
    preview();
})();
