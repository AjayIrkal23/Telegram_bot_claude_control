// The screens and states of the app core. An example for the areas too: `do` gets the page and the fake PCs.
import { groupCode } from '../src/core/lib/bytes.ts';
import { scenes as pwa } from '../src/core/pwa/scenes.mjs';

const CODE = Uint8Array.from({ length: 16 }, (_, i) => i * 13 + 7);
const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
const code = groupCode([...CODE].map((byte) => byte.toString(2).padStart(8, '0')).join('').padEnd(130, '0').match(/.{5}/g).map((bits) => LETTERS[parseInt(bits, 2)]).join(''));

const button = (page, name) => page.getByRole('button', { name, exact: true });
/** The button that is held: "Hold to restart girni". */
export const held = (page) => page.getByRole('button', { name: /^Hold/ });
/** Answers an open question ("Turn Wi-Fi off on mercy") and waits until its sheet has gone. */
export const sayYes = async (page) => {
  await page.locator('dialog[open] [data-answer]').click();
  await page.waitForTimeout(350);
};
/** Holds the button for as long as it wants to be held. */
export async function hold(page) {
  const box = await held(page).boundingBox();
  await page.mouse.move(box.x + 40, box.y + 20);
  await page.mouse.down();
  await page.waitForTimeout(1350);
  await page.mouse.up();
}
/** Types the PIN of the fake PCs on the keypad. */
export async function typePin(page, pin = '246813') {
  for (const digit of pin) await button(page, digit).click();
}

const now = () => Date.now() / 1000;
const change = (over) => ({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root', ...over });
const audit = {
  more: true,
  rows: [
    ['act', { act: 'net.dns.set', args: { auto: false, dns: ['1.1.1.1'] } }], ['act_fail', { act: 'svc.system', args: { unit: 'gdm.service', op: 'stop' }, code: 'need_danger' }],
    ['screen_open', { monitor: 'DP-4' }], ['use', { act: 'files.trash', args: { items: ['/home/mercy/Downloads/report.pdf'] } }], ['unlock', {}], ['unlock_fail', { code: 'wrong_pin' }],
    ['use', { act: 'apps.launch', args: { id: '<img src=x onerror=alert(1)>' } }], ['auth', {}],
  ].map(([ev, detail], i) => ({ seq: 100 - i, ts: Math.round(now() - i * 4200), device: 'a1', label: i % 3 ? 'Ajay\'s phone' : 'Chrome on Windows', ev, detail })),
};
const jobs = () => ({ rows: [{ id: 'j1', title: 'Upgrade 147 packages', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.43, line: 'Unpacking libgnome-desktop-4-2 (44.5-1) over (44.4-1)', started: now() - 90, root: true }] });

/** A PC with another system: its words, and fewer pages. */
const WINDOWS = { system: 'windows', pages: ['overview', 'screen', 'terminal', 'files', 'wifi', 'bluetooth', 'power', 'processes', 'paired', 'activity', 'app'] };

export const scenes = [
  { name: 'home', set: { door: 'tg', pcs: { mercy: { acts: { 'vpc.audit': audit } }, girni: { acts: { 'vpc.audit': audit } } } } },
  { name: 'home-locked', set: { pcs: { mercy: { unlocked: false }, girni: { unlocked: false } } } },
  { name: 'home-telegram-locked', set: { door: 'tg', pcs: { mercy: { unlocked: false }, girni: { unlocked: false } } } },
  { name: 'home-girni-off', set: { door: 'tg', pcs: { girni: { online: false } } } },
  { name: 'home-both-off', set: { door: 'tg', pcs: { mercy: { online: false }, girni: { online: false } } }, wait: 2600 },
  { name: 'home-girni-new', set: { door: 'tg', pcs: { girni: { paired: false } } } },
  { name: 'home-girni-absent', set: { door: 'tg', pcs: { girni: { paired: false, online: false } } } },
  { name: 'home-of-girni', set: { door: 'tg', page: 'girni' } },
  {
    name: 'home-went-off', set: { door: 'tg' }, wait: 1200,
    do: async ({ page, pcs }) => { await page.waitForTimeout(500); pcs.girni.online = false; pcs.girni.drop(); await button(page, 'Switch on').click(); await page.waitForTimeout(200); },
  },
  { name: 'windows', set: { door: 'tg', pcs: { mercy: WINDOWS } } },
  { name: 'windows-page', set: { door: 'tg', path: ['mercy', 'settings', 'app'], pcs: { mercy: WINDOWS } } },
  { name: 'windows-connect', set: { pcs: { mercy: { ...WINDOWS, paired: false }, girni: { paired: false } } } },
  { name: 'home-more',set: { door: 'tg' }, do: async ({ page }) => { await button(page, 'More for mercy').click(); } },
  { name: 'connect', set: { pcs: { mercy: { paired: false }, girni: { paired: false } } } },
  {
    name: 'connect-wrong', set: { pcs: { mercy: { paired: false, code: new Uint8Array(16) }, girni: { paired: false } } },
    do: async ({ page }) => { await page.getByLabel('Pairing code').fill(code); await button(page, 'Connect').click(); await page.getByRole('alert').waitFor(); },
  },
  {
    name: 'connect-kind', set: { pcs: { mercy: { paired: false }, girni: { paired: false } } },
    do: async ({ page }) => { await page.getByRole('button', { name: /Connect by number/ }).click(); },
  },
  {
    name: 'connect-number', set: { pcs: { mercy: { paired: false }, girni: { paired: false } } },
    do: async ({ page }) => { await page.getByRole('button', { name: /Connect by number/ }).click(); await button(page, 'Connect this browser').click(); await page.getByText('left').waitFor(); },
  },
  {
    name: 'connect-named', set: { pcs: { mercy: { paired: false }, girni: { paired: false } } },
    do: async ({ page, pcs }) => {
      await page.getByRole('button', { name: /Connect by number/ }).click();
      await button(page, 'Connect this browser').click();
      await page.getByText('left').waitFor();
      await pcs.mercy.waiting.answer(true);
      await page.getByText('Name this browser').waitFor();
    },
  },
  { name: 'refused', set: { path: ['mercy', 'overview'] }, do: async ({ page, pcs }) => { pcs.mercy.devices.clear(); pcs.mercy.drop(); await page.getByRole('alert').waitFor(); } },
  { name: 'page-locked', set: { door: 'tg', path: ['mercy', 'overview'], pcs: { mercy: { unlocked: false } } } },
  { name: 'unlock', set: { door: 'tg', path: ['mercy', 'settings', 'paired'], pcs: { mercy: { unlocked: false } } }, do: async ({ page }) => { await typePin(page, '2468'); } },
  {
    name: 'unlock-letters', set: { path: ['girni', 'settings', 'paired'], pcs: { girni: { unlocked: false } } },
    do: async ({ page }) => { await button(page, 'abc').click(); await button(page, 'k').click(); },
  },
  {
    name: 'unlock-wrong', set: { door: 'tg', path: ['girni', 'settings', 'paired'], pcs: { girni: { unlocked: false } } },
    do: async ({ page }) => { await typePin(page, '135791'); await button(page, 'Unlock').click(); await page.getByRole('alert').waitFor(); },
  },
  { name: 'unlock-no-pin', set: { door: 'tg', path: ['girni', 'settings', 'paired'], pcs: { girni: { unlocked: false, pin: null } } }, do: async ({ page }) => { await page.getByText('has no PIN yet').waitFor(); } },
  {
    name: 'unlock-fingerprint', set: { door: 'tg', size: 'phone', path: ['mercy', 'settings', 'paired'], pcs: { mercy: { unlocked: false } } },
    do: async ({ page }) => { await typePin(page); await button(page, 'Unlock').click(); await button(page, 'Switch on').waitFor(); },
  },
  {
    name: 'hold', set: {
      door: 'tg', pcs: { girni: { acts: { 'power.impact': {
        running: [{ name: 'pm2-docketrun', why: 'counting and uploads stop' }, { name: 'cvat', why: 'CVAT stops; its containers are removed' }, { name: 'DOCKET-Flask_Application-5001', why: 'does not start again by itself' }],
        users: [{ user: 'docketrun', idle_s: 180 }],
      } } } },
    },
    do: async ({ page }) => { await button(page, 'More for girni').click(); await button(page, 'Restart').click(); await held(page).waitFor(); },
  },
  {
    name: 'question', set: { path: ['mercy', 'settings', 'paired'] },
    do: async ({ page }) => { await button(page, 'More for Chrome on Windows').click(); await button(page, 'Remove').click(); await page.locator('[data-answer]').waitFor(); },
  },
  {
    name: 'proof', set: { door: 'tg' },
    do: async ({ page }) => {
      await button(page, 'More for mercy').click();
      await page.getByRole('button', { name: 'Restart' }).click();
      await held(page).waitFor();
      await page.waitForTimeout(300);
      await hold(page);
      await page.getByText('for this one step').waitFor();
    },
  },
  { name: 'change', set: { path: ['mercy', 'settings'] }, do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.change(change()); await page.getByRole('button', { name: /Keep on/ }).waitFor(); } },
  {
    // A page over all the bars, as the live screen and the terminal have it: the question stands below it and can be answered.
    name: 'change-covered', set: { path: ['mercy', 'settings', 'paired'] },
    do: async ({ page, pcs }) => {
      await page.waitForTimeout(300);
      await page.evaluate(() => {
        const cover = document.createElement('div');
        cover.dataset.covers = '';
        cover.style = 'position:fixed;z-index:4;inset:0 auto auto 0;width:100%;height:var(--height);visibility:visible;background:var(--ground)';
        document.querySelector('main [data-pc]').append(cover);
        document.getElementById('root').style.visibility = 'hidden';
      });
      pcs.mercy.change(change());
      await page.getByRole('button', { name: /Keep on/ }).click({ trial: true });
      const [over, under] = await Promise.all(['[data-covers]', '[data-bars]'].map((part) => page.locator(part).boundingBox()));
      if (over.y + over.height > under.y + 1) throw new Error('the page covers the question');
    },
  },
  { name: 'change-count', set: { path: ['girni', 'settings'] }, do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.girni.change(change({ kind: 'count', what: 'Restart', net: false, keep_act: undefined, undo_act: 'power.cancel', seconds_left: 8 })); await button(page, 'Cancel').waitFor(); } },
  { name: 'change-timed', set: { door: 'tg' }, wait: 800, do: async ({ page, pcs }) => { await page.waitForTimeout(400); pcs.mercy.change(change({ kind: 'timed', what: 'Wi-Fi off', keep_act: undefined, seconds_left: 252 })); await page.waitForTimeout(200); pcs.mercy.online = false; pcs.mercy.drop(); } },
  { name: 'ask', set: { door: 'tg', path: ['mercy', 'settings'] }, do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.send({ t: 'ask', ask: { id: 'a', kind: 'confirm', device: 'AA', name: 'MX Keys <b>Mini</b>', value: '482 911' } }); await page.getByText('482 911').waitFor(); } },
  { name: 'settings', set: { door: 'tg', path: ['girni', 'settings'] } },
  { name: 'paired', set: { door: 'tg', path: ['girni', 'settings', 'paired'] } },
  {
    name: 'paired-code', set: { door: 'tg', path: ['mercy', 'settings', 'paired'], pcs: { mercy: { acts: { 'vpc.pair.code': { sealed: { code, expires: now() + 295 } } } } } },
    do: async ({ page }) => {
      await page.getByRole('button', { name: /Add a device/ }).click();
      await button(page, 'Show code').click();
      await held(page).waitFor();
      await page.waitForTimeout(300);
      await hold(page);
      await page.getByText('for this one step').waitFor();
      await typePin(page);
      await button(page, 'Confirm').click();
      await button(page, 'Copy').waitFor();
    },
  },
  { name: 'approve', set: { door: 'tg', path: ['mercy', 'settings', 'paired', 'approve'] }, do: async ({ page }) => { await page.getByLabel(/number that the browser/).fill('54567992'); } },
  { name: 'activity', set: { door: 'tg', path: ['mercy', 'settings', 'activity'], pcs: { mercy: { acts: { 'vpc.audit': audit }, topics: { jobs } } } } },
  { name: 'app', set: { door: 'tg', path: ['mercy', 'settings', 'app'] } },
  { name: 'app-browser', set: { path: ['mercy', 'settings', 'app'] }, do: async ({ page }) => { await page.getByText('What protects you').scrollIntoViewIfNeeded(); await page.getByText('The PIN protects').scrollIntoViewIfNeeded(); } },
  { name: 'search', set: { door: 'tg' }, do: async ({ page }) => { await page.getByRole('button', { name: /^Search/ }).first().click(); await page.getByRole('searchbox').fill('re'); await page.waitForTimeout(300); } },
  { name: 'search-empty', set: { door: 'tg' }, do: async ({ page }) => { await page.getByRole('button', { name: /^Search/ }).first().click(); } },
  { name: 'job', set: { door: 'tg', path: ['mercy', 'settings'] }, do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.send({ t: 'job', job: jobs().rows[0] }); await page.getByText('43 %').waitFor(); } },
  { name: 'reconnecting', set: { path: ['mercy', 'settings'] }, wait: 2600, do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.online = false; pcs.mercy.drop(); } },
  { name: 'rail', set: { size: { width: 768, height: 1024 }, path: ['girni', 'settings'] } },
  { name: 'laptop', set: { size: 'laptop', door: 'tg' } },
  ...pwa,
];
