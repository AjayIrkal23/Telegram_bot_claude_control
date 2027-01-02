// The core's pages empty, loading, broken and full of long texts (ui-shell.md 2.1), and its rarer sheets: they stand behind those of scenes.mjs.
import { button, held, hold, proves, typePin, unlocks } from './hands.mjs';

const now = () => Date.now() / 1000;
const ACTIVITY = ['mercy', 'settings', 'activity'];
const PAIRED = ['mercy', 'settings', 'paired'];
const APP = ['mercy', 'settings', 'app'];
const LONG = 'A very long name that he gave it himself and never shortened';
const FOLDER = '/home/mercy/Documents/CODE_FILES/Telegram_bot_claude_control/vpc/web/src/core';
/** A name of 60 characters in which there is no place to break. */
const WORD = 'DOCKETRUNflaskApplicationCountingAndUploadsOfTheWholeHarbour';
const named = { id: '81b2c3d4e5f60721', label: WORD, door: 'web', phone: false, origin: 'https://pc.docketrun.in', browser: null, last_used: now() - 3600, this: false };
const remove = async (page) => {
  await button(page, `More for ${WORD}`).click();
  await button(page, 'Remove').click();
  await page.locator('dialog[open] [data-answer]').waitFor();
};

const refused = (msg) => () => { throw { code: 'failed', msg }; };
const never = () => new Promise(() => {});
const wait = (text) => async ({ page }) => { await page.getByText(text).first().waitFor(); };
/** The PC asks something by itself while a Bluetooth device wants in. */
const ask = (kind, value, says) => async ({ page, pcs }) => {
  await page.waitForTimeout(300);
  pcs.mercy.send({ t: 'ask', ask: { id: 'a', kind, device: 'AA', name: 'Keyboard of the meeting room on the second floor', value } });
  await page.getByText(says).waitFor();
};
const CHANGE = { id: 'c9', kind: 'rev', what: 'Address, gateway and name servers of Office network with a long name', net: true, seconds_left: 60, state: 'pending', keep_act: 'change.keep_root' };

const log = {
  more: true,
  rows: [
    ['act', { act: 'files.trash', args: { items: [`${FOLDER}/a-file-with-an-exceedingly-long-name-that-goes-on-and-on.report.final.pdf`] } }],
    ['act_fail', { act: 'svc.system', args: { unit: 'docker-compose-application-with-a-very-long-unit-name@5001.service', op: 'restart' }, code: 'failed' }],
    ['unlock_fail', { code: 'wrong_pin' }],
  ].map(([ev, detail], i) => ({ seq: 9 - i, ts: Math.round(now() - i * 90_000), device: 'a1', label: LONG, ev, detail })),
};
const busy = {
  terms: {
    rows: [
      { id: 't1', title: LONG, root: true, folder: FOLDER, command: 'node', created: now() - 7200, dead: false },
      { id: 't2', title: 'build', root: false, folder: '/home/mercy', command: 'bash', created: now() - 60, dead: false },
    ],
  },
  slow: { disks: [{ mount: '/media/mercy/a-backup-drive-with-a-long-label', total: 4e12, used: 3.98e12, avail: 2e10 }], temps: [{ label: 'Package id 0', c: 97 }], fans: [], smart: [], claude_sessions: 0, course: [] },
  updates: {
    apt: Array.from({ length: 147 }, (_, i) => ({ name: `library-${i}`, from: '1.0', to: '1.1', security: i < 12 })), snap: [],
    firmware: [{ device: 'System', name: 'UEFI', from: '1.0', to: '1.1' }], reboot_required: ['linux-image'], auto: true, listed_at: now(),
  },
  identity: { os: 'Ubuntu', kernel: '', cpu: '', threads: 16, ram_total: 32e9, gpus: [], boot_at: 0, reboot_required: ['linux-image'] },
  services: { failed: 3, rows: [] },
};
const job = { id: 'j9', title: 'Copy 1,248 photographs from the camera card to the server in the office', kind: 'files.copy', state: 'running', progress: 0.07, line: '', started: now(), root: false };

export const scenes = [
  {
    name: 'home-full', set: { door: 'tg', get pcs() { return { mercy: { topics: busy, acts: { 'vpc.audit': log } } }; } },
    do: async ({ page, pcs }) => {
      await page.waitForTimeout(300);
      pcs.mercy.send({ t: 'job', job });
      for (const text of ['7 %', 'Disk almost full']) await page.getByText(text).first().waitFor();   // measured only when all is there
    },
  },
  { name: 'activity-empty', set: { door: 'tg', path: ACTIVITY }, do: wait('Nothing was done here yet.') },
  { name: 'activity-loading', set: { door: 'tg', path: ACTIVITY, pcs: { mercy: { acts: { 'vpc.audit': never } } } }, wait: 900 },
  { name: 'activity-error', set: { door: 'tg', path: ACTIVITY, pcs: { mercy: { acts: { 'vpc.audit': refused('The log could not be read: the disk of this PC is full.') } } } }, do: wait(/disk of this PC is full/) },
  { name: 'activity-long', set: { door: 'tg', path: ACTIVITY, pcs: { mercy: { acts: { 'vpc.audit': log }, topics: { jobs: { rows: [{ ...job, started: now() - 40 }] } } } } }, do: wait('Show earlier') },
  { name: 'paired-loading', set: { door: 'tg', path: PAIRED, pcs: { mercy: { topics: { devices: undefined } } } }, wait: 900 },
  { name: 'paired-empty', set: { door: 'tg', path: PAIRED, pcs: { mercy: { topics: { devices: { browser_door: false, rows: [] } } } } }, wait: 900 },
  {
    name: 'paired-refused', set: { path: PAIRED, pcs: { mercy: { acts: { 'vpc.devices.remove': refused('mercy could not remove it: its own list of devices is being written by another program.') } } } },
    do: async ({ page }) => {
      await page.getByRole('button', { name: 'More for Chrome on Windows', exact: true }).click();
      await page.getByRole('button', { name: 'Remove', exact: true }).click();
      await page.locator('dialog[open] [data-answer]').click();
      await page.getByText(/being written by another program/).waitFor();
    },
  },
  { name: 'question-long', set: { path: PAIRED, pcs: { mercy: { topics: { devices: { browser_door: false, rows: [named] } } } } }, do: ({ page }) => remove(page) },
  {
    name: 'refusal-long',
    set: {
      path: PAIRED,
      pcs: { mercy: { topics: { devices: { browser_door: false, rows: [named] } }, acts: { 'vpc.devices.remove': () => { throw { code: 'refused', msg: `${WORD} is the only device that may still change mercy.` }; } } } },
    },
    do: async ({ page }) => { await remove(page); await page.locator('dialog[open] [data-answer]').click(); await page.getByText(/the only device that may/).waitFor(); },
  },
  {
    name: 'hold-long',
    set: { door: 'tg', pcs: { girni: { acts: { 'power.impact': { running: [{ name: WORD, why: 'does not start again by itself' }], users: [{ user: WORD, idle_s: 180 }] } } } } },
    do: async ({ page }) => { await button(page, 'More for girni').click(); await button(page, 'Restart girni').click(); await held(page).waitFor(); },
  },
  {
    name: 'search-none', set: { door: 'tg' },
    do: async ({ page }) => { await page.getByRole('button', { name: /^Search/ }).first().click(); await page.getByRole('searchbox').fill('qqqqqqqq zzzzzzzz'); await page.waitForTimeout(300); },
  },
  { name: 'unstarted', set: { init: 'const real = window.fetch; window.fetch = (url, ...rest) => (url === \'/config.json\' ? Promise.reject(new TypeError(\'offline\')) : real(url, ...rest));' }, do: wait('The PC does not answer') },
  { name: 'new-pin', set: { door: 'tg', path: APP }, do: async ({ page }) => { await page.getByText('Change the PIN').click(); await page.locator('dialog[open]').waitFor(); } },
  {
    name: 'home-job', set: { door: 'tg' },
    do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.send({ t: 'job', job: { ...job, progress: null } }); await page.getByText(job.title).first().waitFor(); },
  },
  { name: 'lock-all', do: async ({ page }) => { await button(page, 'Lock everything').click(); await page.locator('dialog[open] [data-answer]').waitFor(); } },
  { name: 'turn-off', set: { door: 'tg', path: APP }, do: async ({ page }) => { await page.getByRole('button', { name: /^Turn off Docketrun Assist/ }).click(); await held(page).waitFor(); } },
  {
    name: 'away', set: { door: 'tg', path: ['girni', 'overview'] },
    do: async ({ page, pcs }) => { await page.waitForTimeout(500); pcs.girni.online = false; pcs.girni.drop(); await page.getByText('girni does not answer').first().waitFor(); },
  },
  { name: 'silent', set: { door: 'tg', path: PAIRED, pcs: { mercy: { topics: { devices: undefined } } } }, do: async ({ page }) => { await page.getByText('has not answered').waitFor({ timeout: 15_000 }); } },
  { name: 'paired-locked', set: { path: PAIRED, pcs: { mercy: { unlocked: false } } }, do: async ({ page }) => { await page.locator('dialog[open]').waitFor(); await page.keyboard.press('Escape'); await page.locator('dialog[open]').waitFor({ state: 'detached' }); } },
  { name: 'paired-one', set: { door: 'tg', path: PAIRED }, do: async ({ page }) => { await button(page, 'More for The laptop with the long name in the living room').click(); await page.locator('dialog[open]').waitFor(); } },
  { name: 'paired-own', set: { door: 'tg', path: ['girni', 'settings', 'paired'] }, do: async ({ page }) => { await button(page, 'Set up').click(); await button(page, 'Show code').waitFor(); } },
  {
    name: 'approve-wrong',
    set: { door: 'tg', path: [...PAIRED, 'approve'], pcs: { mercy: { acts: { 'vpc.web.approve': () => { throw { code: 'not_found', msg: '' }; } } } } },
    do: async ({ page }) => {
      await page.getByLabel(/number that the browser/).fill('54567992');
      await button(page, 'Allow').click();
      await held(page).waitFor();
      await page.waitForTimeout(300);
      await hold(page);
      await typePin(page);
      await proves(page).click();
      await page.getByText(/somebody is in between/).waitFor();
    },
  },
  {
    name: 'unlock-signs', set: { path: ['girni', 'settings', 'paired'], pcs: { girni: { unlocked: false } } },
    do: async ({ page }) => { await button(page, 'abc').click(); await button(page, '#+=').click(); await button(page, '€').click(); },
  },
  {
    // The fake PC counts wrong PINs, but does not make this device wait: its answer is changed on the way.
    name: 'unlock-waits', set: { door: 'tg', path: ['girni', 'settings', 'paired'], pcs: { girni: { unlocked: false } } },
    do: async ({ page, pcs: { girni } }) => {
      const { accept } = girni;
      girni.accept = (out, ...rest) => accept.call(girni, (text) => {
        const said = JSON.parse(text);
        out(said.code === 'wrong_pin' ? JSON.stringify({ ...said, code: 'locked_out', extra: { until: now() + 900 } }) : text);
      }, ...rest);
      girni.drop();
      await page.waitForTimeout(2500);
      if (!await page.locator('dialog[open]').count()) await page.getByRole('button', { name: /^Unlock/ }).first().click();
      await typePin(page, '135791');
      await unlocks(page).click();
      await page.getByText('Try again at').waitFor();
    },
  },
  {
    name: 'unlock-passkey', set: { path: PAIRED, pcs: { mercy: { unlocked: false } } },
    do: async ({ page }) => { await typePin(page); await unlocks(page).click(); await page.getByText('Use fingerprint or face').waitFor(); },
  },
  {
    name: 'change-applying', set: { path: ['mercy', 'settings'] },
    do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.change({ ...CHANGE, state: 'applying' }); await page.getByText(/^Applying/).waitFor(); },
  },
  {
    name: 'change-long', set: { path: ['mercy', 'settings'] },
    do: async ({ page, pcs }) => { await page.waitForTimeout(300); pcs.mercy.change(CHANGE); await page.getByRole('button', { name: /Keep on/ }).waitFor(); },
  },
  { name: 'ask-pin', set: { door: 'tg', path: ['mercy', 'settings'] }, do: ask('pin', null, 'Type the PIN of the device') },
  { name: 'ask-show', set: { door: 'tg', path: ['mercy', 'settings'] }, do: ask('show', '482911', 'Type this number on the device') },
  // Telegram's five clients with their safe areas, their back button and what they draw around the page.
  ...['android', 'ios', 'tdesktop', 'weba', 'webk'].map((frame) => ({ name: `frame-${frame}`, set: { door: 'tg', frame, path: ['mercy', 'settings'] } })),
];
