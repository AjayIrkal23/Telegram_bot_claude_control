// The real pages of the setup against the real web.py and Setup, pressed one way each (test_install_press.py).
//   node setup_press.mjs <address> <way> <line of the server> <token> <another token> <invitation> …
// `tap <link>` on the output asks the test to tap Start on the phone, `off` to take the old PC off the list; it answers with a line.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { createInterface } from 'node:readline';

import { chrome } from '../../web/scripts/chrome.mjs';

const { chromium } = createRequire(new URL('../../web/package.json', import.meta.url))('playwright');
const [url, way, line, token, other, ...invitations] = process.argv.slice(2);
const answers = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const ask = async (word) => {
  console.log(word);
  await answers.next();
};

const browser = await chromium.launch(chrome);
const page = await browser.newPage();
page.setDefaultTimeout(12000);
const on = (name) => page.waitForSelector(`main[data-page="${name}"]`);
const next = () => page.locator('button[type="submit"]').click();
const press = (label) => page.getByRole('button', { name: label, exact: true }).click();
const fill = (label, text) => page.getByLabel(label, { exact: true }).fill(text);
const says = (text) => page.locator('#result', { hasText: text }).waitFor();
const link = () => page.locator('main a[href^="https://t.me/"]').getAttribute('href');
const called = (name) => `Another of your PCs is called ${name}. If it is the same PC after a new setup, take the old one off `
  + 'the list first; otherwise give this PC another name.';

async function toTheBot() {
  await page.goto(url);
  await press('Start');
  await on('invite');
  await next();
  await on('name');
  await fill('Name', 'studio');
  await next();
  await on('shared');
  await next();
  await on('server');
  await fill('Public address, or the line of your server', line);
  await next();
  await on('bot');
}

async function toTheOwner() {
  await toTheBot();
  await fill('Token of the bot', token);
  await next();
  await on('owner');
}

const ways = {
  async anotherBot() {                    // Telegram is silent once, then the owner; back to the bot, and another one
    await toTheOwner();
    await ask(`tap ${await link()}`);
    await says('is the owner');
    await press('Back');
    await on('bot');
    await fill('Token of the bot', other);
    await next();
    await on('owner');
    await ask(`tap ${await link()}`);
    await says('is the owner');
  },
  async takenName() {
    await toTheOwner();
    await ask(`tap ${await link()}`);
    await says(called('studio'));
    await fill('Name of this PC', 'lab');
    await press('Use this name');
    await says('is the owner');
  },
  async againAlone() {                    // the same PC after a new setup: he takes the old one off the list of the bot
    await toTheOwner();
    await ask(`tap ${await link()}`);
    await says(called('studio'));
    await ask('off');
    await fill('Name of this PC', 'studio');
    await press('Use this name');
    await says('is the owner');
  },
  async againInvited() {                  // the same with an invitation: the names in it are those of before
    await page.goto(url);
    await press('Start');
    await on('invite');
    await fill('Invitation', invitations[0]);
    await says('From girni, valid until');        // checked by itself: one Next goes on, a second would press the next page's
    await next();
    await on('name');
    await fill('Name', 'mercy');
    await next();
    await says(`${called('mercy')} When the old one is off the list, make a new invitation: this one still names it.`);
    await press('Back');
    await on('invite');
    await fill('Invitation', invitations[1]);
    await says('From girni, valid until');
    await next();
    await on('name');
    await fill('Name', 'mercy');
    await next();
    await on('shared');
  },
  async backKeeps() {
    await toTheOwner();
    await ask(`tap ${await link()}`);
    await says('is the owner');
    await next();
    await on('folders');
    await next();
    await on('pin');
    await fill('PIN, 6 to 32 characters', 'k3v9-pq7');
    await fill('PIN again', 'k3v9-pq7');
    await press('Back');
    await on('folders');
    await next();
    await on('pin');
    assert.equal(await page.getByLabel('PIN again', { exact: true }).inputValue(), 'k3v9-pq7');
  },
  async installTwice() {                  // a double click is one run
    await toTheOwner();
    await ask(`tap ${await link()}`);
    await says('is the owner');
    await next();
    await on('folders');
    await next();
    await on('pin');
    await fill('PIN, 6 to 32 characters', 'k3v9-pq7');
    await fill('PIN again', 'k3v9-pq7');
    await next();
    await on('login');
    await next();
    await page.getByRole('button', { name: 'Install', exact: true }).dblclick();
    await on('end');
  },
  async webhook() {
    await toTheBot();
    await fill('Token of the bot', token);
    await next();
    await press('Take it over now');
    await on('owner');
    await page.route('**/api/**', (route) => route.abort());                  // the program is gone
    await on('closed');
    await page.getByText('The webhook at hooks.example.com was removed; nothing else was changed.').waitFor();
  },
};

try {
  await ways[way]();
} catch (error) {
  process.stderr.write(`${way} on ${await page.locator('main').getAttribute('data-page')}: ${error.message}\n`
    + `${await page.locator('main').innerText()}\n`);
  process.exitCode = 1;
} finally {
  await browser.close();
  process.stdin.destroy();
}
