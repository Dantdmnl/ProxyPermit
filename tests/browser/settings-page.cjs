'use strict';

const assert = require('node:assert/strict');

// The settings show one group at a time, and the form of a function opens with a button.
const group = (page, name) => page.evaluate(hash => { location.hash = hash; }, name);

async function openGroup(page, base, locale, name) {
    // An address that only differs in its fragment does not load the page again, so the fragment comes afterwards.
    await page.goto(`${base}/settings?lang=${locale}`);
    await group(page, name);
}

async function openForm(page, card) {
    const button = page.locator(`#${card} [data-setup]`);
    await button.waitFor();
    if (await button.getAttribute('aria-expanded') === 'false') await button.click();
}

// The button of a function without a form.
async function press(page, card) {
    await page.locator(`#${card} [data-setup]:not([aria-expanded])`).click();
}

// The window that asks for the password, after a form was saved.
async function confirm(page, password) {
    const field = page.locator('#confirmPassword[open] [name=password]');
    await field.waitFor();
    assert.equal(await field.evaluate(input => document.activeElement === input && input.value === ''), true);
    await field.fill(password);
    await page.keyboard.press('Enter');
}

// The documentation is about the release, so its pictures do not name the test version that made them.
const showRelease = page => page.addInitScript(() => document.addEventListener('DOMContentLoaded', () => {
    const version = document.querySelector('.sidebar-footer')?.firstChild;
    if (version) version.textContent = version.textContent.replace(/-dev\.\d+/, '');
}));

module.exports = { group, openGroup, openForm, press, confirm, showRelease };
