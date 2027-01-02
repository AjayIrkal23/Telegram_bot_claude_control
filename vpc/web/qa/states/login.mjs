// Signing in, connecting and the PIN in every state that can be. The scenes stand in scripts/scenes.mjs and what it gathers.
import { button, typePin } from '../../scripts/hands.mjs';

export const only = [
  'login', 'login-wrong', 'login-busy', 'login-unlock', 'login-thrown-out', 'connect', 'connect-wrong', 'connect-kind', 'connect-number', 'connect-named', 'windows-connect', 'refused',
  'unlock', 'unlock-letters', 'unlock-signs', 'unlock-wrong', 'unlock-waits', 'unlock-no-pin', 'unlock-fingerprint', 'unlock-passkey', 'new-pin', 'proof', 'paired-code', 'approve', 'approve-wrong',
];

/** What Home asks for once the PC lets the browser in. */
export const answers = { 'vpc.audit': { rows: [], more: false } };

const FORM = 'a form has no list that could be empty; its fields are empty in the usual state';
const DESK = 'nothing of a desktop is shown before a PC is unlocked';
export const impossible = {
  'login:empty': FORM, 'login:no-desktop': DESK, 'connect:empty': FORM, 'connect:no-desktop': DESK,
  'connect:locked': 'a device that is not connected has no lock yet: the PIN comes after the code (the scenes unlock…)',
};

const WEB = { user: 'ajay', password: 'correct horse battery staple' };
const CODE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
export const givesCode = { 'vpc.pair.code': { sealed: { code: CODE, expires: Date.now() / 1000 + 295 } } };
const visitor = { mercy: { paired: false, web: WEB }, girni: { paired: false } };
const unpaired = { mercy: { paired: false }, girni: { paired: false } };
const PAIRED = ['mercy', 'settings', 'paired'];
export const opened = (set, then = async () => {}, wait = 400) => Object.assign((...args) => then(...args), { set, wait });

/** These scenes are pressed whole: their buttons look like those of an earlier one, but something else stands behind them. */
export const whole = (names, states) => { for (const name of names) states[name].again = true; return states; };

/** A page that has no address of its own (signing in, the search) gets its name, so that the list knows that it was seen. */
export const named = (id, then = async () => {}) => async (page, world) => {
  await then(page, world);
  await page.evaluate((name) => history.replaceState({ ...history.state, path: ['', name] }, ''), id);
};
/** On a phone in Telegram, on a locked page: the PIN, then the fingerprint switched on. A question that wants the PIN goes through with the hold alone then. */
export const finger = async (page) => {
  await page.waitForTimeout(400);
  if (!await page.locator('dialog[open]').count()) await page.getByRole('button', { name: /^Unlock / }).first().click();       // not every page asks by itself
  await typePin(page);
  await page.locator('dialog[open]').getByRole('button', { name: /^Unlock / }).click();
  if (await page.evaluate(() => /Android|iPhone/.test(navigator.userAgent))) await button(page, 'Switch on').click();
  await page.locator('dialog[open]').waitFor({ state: 'detached' });
};

const signIn = async (page) => {
  await page.locator('input[name=username]').fill('ajay');
  await page.locator('input[name=password]').fill('any words');
  await button(page, 'Sign in').click();
};
const byCode = async (page) => {
  await page.getByLabel('Pairing code').fill(CODE);
  await button(page, 'Connect').click();
};
/** The PC takes the connection, says who it is, and no more. */
const silent = (go) => async (page, { pcs: { mercy } }) => {
  const { accept } = mercy;
  mercy.accept = (...args) => Object.assign(accept.apply(mercy, args), { receive: () => {} });
  mercy.drop();
  await page.waitForTimeout(1500);
  await go(page);
};
const away = (go) => async (page, { pcs, settle }) => { pcs.mercy.online = false; pcs.mercy.drop(); await go(page); await settle(); };
/** The PC refuses this device with one of the codes of contracts 5.1. */
const refuses = (code) => async (page, { pcs: { mercy } }) => {
  mercy.devices.get = () => { throw { code, msg: '' }; };
  mercy.drop();
  await page.getByRole('alert').waitFor();
};
const number = (then) => async (page, world) => {
  await page.getByRole('button', { name: /Connect by number/ }).click();
  await button(page, 'Connect this browser').click();
  await page.getByText('left').waitFor();
  await then(page, world);
};
const newPin = (times) => async (page) => {
  await page.getByText('has no PIN yet').waitFor();
  await typePin(page, '135791');
  if (times === 1) return;
  await button(page, 'Next').click();
  await page.getByText('Type it once more.').waitFor();
  await page.keyboard.type('135791');
};
const NO_PIN = { door: 'tg', path: ['girni', 'settings', 'paired'], pcs: { girni: { unlocked: false, pin: null } } };
const locked = (path, over) => ({ door: 'tg', path, pcs: { mercy: { unlocked: false, ...over } } });

export function states(from) {
  return whole(['connect:pastes', 'approve:finger', 'code:finger'], {
    'login:filled': from('login'),
    'login:loading': opened({ pcs: visitor }, silent(signIn)),
    'login:error': from('login-wrong'),
    'login:offline': opened({ pcs: visitor }, away(signIn)),
    'login:locked': from('login-busy'),
    'login:shared': opened({ list: ['girni'], page: 'girni', pcs: { girni: { paired: false, web: WEB } } }, named('login')),
    'connect:filled': from('connect'),
    'connect:loading': opened({ pcs: unpaired }, silent(byCode)),
    'connect:error': from('connect-wrong'),
    'connect:offline': opened({ pcs: unpaired }, away(byCode)),
    'connect:shared': opened({ door: 'tg', path: ['girni', 'connect'], pcs: { girni: { paired: false } } }),
    // What no scene shows, named after what stands there.
    'connect:pastes': opened({ pcs: unpaired, init: `navigator.clipboard.readText = async () => '${CODE}';` }),
    'connect:owner': opened({ door: 'tg', path: ['mercy', 'overview'] }, refuses('not_owner')),
    'connect:door': opened({ path: ['mercy', 'overview'] }, refuses('door_closed')),
    'number:refused': opened({ pcs: unpaired }, number(async (page, { pcs }) => { await pcs.mercy.waiting.answer(false); await page.getByText('Not allowed.').waitFor(); })),
    'number:crowded': opened({ pcs: unpaired }, async (page, { pcs }) => {
      pcs.mercy.crowded = '12345678';
      await page.getByRole('button', { name: /Connect by number/ }).click();
      await button(page, 'Connect this browser').click();
      await page.getByText('Code from your phone').waitFor();
    }),
    'pin:first': opened(NO_PIN, newPin(1)),
    'pin:again': opened(NO_PIN, newPin(2)),
    'pin:finger': opened(locked(PAIRED), async (page, { pcs: { mercy } }) => {
      await finger(page);
      await page.evaluate(() => { window.telegramBio.finger = false; });          // a wet finger: the sheet stays and offers both
      for (const device of mercy.devices.values()) device.until = null;
      mercy.drop();
      await page.waitForTimeout(1500);
      if (!await page.locator('dialog[open]').count()) await page.getByRole('button', { name: /^Unlock/ }).first().click();
      await page.getByText('The PIN of mercy').waitFor({ state: 'attached' });
    }),
    'pin:passkey': opened({ path: PAIRED, pcs: { mercy: { unlocked: false } } }, async (page, { pcs: { mercy } }) => {
      for (const device of mercy.devices.values()) device.passkey = true;
      mercy.drop();
      await button(page, 'Use passkey').waitFor();
    }),
    'approve:finger': opened(locked([...PAIRED, 'approve']), async (page) => { await finger(page); await page.getByLabel(/number that the browser/).fill('54567992'); }),
    'code:finger': opened(
      locked(PAIRED, { acts: givesCode }),
      async (page) => { await finger(page); await page.getByRole('button', { name: /Add a device/ }).click(); await button(page, 'Show code').waitFor(); },
    ),
  });
}
