// The scenes of the installed app, for fit.mjs and look.mjs: they stand behind those of the core in scripts/scenes.mjs.
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.2 Mobile/15E148 Safari/604.1';
const APP = ['mercy', 'settings', 'app'];
const NEWS = [
  'Notifications on your phone, also when the app is closed: a long job has ended, a disk is nearly full, somebody wants in.', 'Files in both directions, several at once.',
  'The live screen has an edge that you can drag up and down, so that the area for the mouse is as large as you like it.', 'The list of the services loads faster.',
];
const BEFORE = [
  'A search over the names of all files, also in folders of root.', 'Two terminals stand side by side on a computer.', 'Restarting a PC says first what stops with it.',
  'The Wi-Fi password of a network can be shared as a picture that another phone reads.', 'Fewer questions for the PIN.',
];
const config = { build: '2099-01-01.2', changes: [{ build: '2099-01-01.2', what: NEWS }, { build: '2099-01-01.1', what: BEFORE }] };

const all = ['access', 'change', 'job', 'disk', 'away', 'forward'].map((kind) => ({ kind, on: kind !== 'forward' }));
const key = 'BAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQ';
const kept = new WeakMap();
/** What the page has told one PC. It belongs to the PC, not to the scene: a run opens one scene many times, each time with new PCs. */
const told = (fake) => kept.get(fake) ?? kept.set(fake, { kinds: null, quiet: '', sub: null }).get(fake);
const get = (_, fake) => ({ key, all, ...told(fake) });
/** `push.*` of a PC: it answers what the page has sent before. */
const push = {
  'push.get': get, 'push.off': (_, fake) => { Object.assign(told(fake), { kinds: null, sub: null }); return true; }, 'push.test': true,
  'push.set': ({ kinds, quiet }, fake) => { Object.assign(told(fake), { kinds, quiet: quiet ?? told(fake).quiet, sub: 'there' }); return get(null, fake); },
};
const pcs = { mercy: { acts: push }, girni: { acts: push } };

/** A browser that has said yes and gives subscriptions without asking its maker's service. */
const allowed = () => {
  Object.defineProperty(Notification, 'permission', { configurable: true, get: () => 'granted' });
  Notification.requestPermission = async () => 'granted';
  let sub = null;
  PushManager.prototype.getSubscription = async () => sub;
  PushManager.prototype.subscribe = async (options) => {
    sub = { endpoint: 'https://fcm.googleapis.com/fcm/send/x', options, getKey: (name) => new Uint8Array(name === 'auth' ? 16 : 65).buffer, unsubscribe: async () => { sub = null; } };
    return sub;
  };
};
const blocked = () => { Object.defineProperty(Notification, 'permission', { configurable: true, get: () => 'denied' }); };
/** Opened from its own icon. */
const standalone = () => {
  const { matchMedia } = window;
  window.matchMedia = (query) => (query.includes('display-mode') ? { matches: true, addEventListener() {}, removeEventListener() {} } : matchMedia.call(window, query));
};
const both = `(${allowed})(); (${standalone})();`;
const offers = `(${allowed})(); window.addEventListener('load', () => { setTimeout(() => {
  const event = Object.assign(new Event('beforeinstallprompt'), { prompt: async () => {}, userChoice: Promise.resolve({ outcome: 'dismissed' }) }); window.dispatchEvent(event); }, 50); });`;

/** `config.json` names the new version only after `window.updated` was set: the PC is updated while the app is open. */
const late = () => {
  const { fetch } = window;
  window.fetch = async (...given) => {
    const answer = await fetch(...given);
    return window.updated && given[0] === '/config.json' ? Response.json({ ...await answer.json(), ...window.config }) : answer;
  };
};

const see = (text) => async ({ page }) => { await page.getByText(text).first().waitFor(); await page.getByText(text).first().scrollIntoViewIfNeeded(); };
const switchOn = async ({ page }) => {
  for (const pc of ['mercy', 'girni']) {
    await page.getByRole('switch', { name: `Notifications of ${pc}` }).click();
    await page.getByText(`What ${pc} tells you here`).waitFor();
  }
};

export const scenes = [
  { name: 'new-version', set: { config }, do: see('New version of Docketrun Assist') },
  { name: 'new-version-telegram', set: { door: 'tg', path: ['girni', 'settings'], config }, do: see('New version of Docketrun Assist') },
  {
    name: 'new-version-waits', set: { path: ['mercy', 'settings'], init: `window.config = ${JSON.stringify(config)}; (${late})();` },
    do: async ({ page, pcs }) => {
      await page.waitForTimeout(300);
      pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: false, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' });
      await page.getByRole('button', { name: /Keep on/ }).waitFor();
      await page.evaluate(() => { window.updated = true; });
      pcs.girni.drop();                                                // a new connection looks for a new version
      await page.getByText('New version, when you are finished here').waitFor();
    },
  },
  { name: 'new-version-app', set: { path: APP, config }, do: async ({ page }) => { await page.getByRole('button', { name: 'Later' }).click(); await page.waitForTimeout(300); await see('Version of this page')({ page }); } },
  {
    name: 'outdated', do: async ({ page, pcs }) => {
      const { accept } = pcs.girni;
      pcs.girni.accept = function newer(out, ...rest) { return accept.call(this, (text) => out(text.replace('"t":"hello","v":1', '"t":"hello","v":2')), ...rest); };
      pcs.girni.drop();
      await see('do not fit')({ page });
    },
  },
  { name: 'notify', set: { path: APP, init: allowed, pcs }, do: async (now) => { await switchOn(now); await see('Notifications on this')(now); } },
  {
    name: 'notify-quiet', set: { path: APP, init: allowed, pcs },
    do: async (now) => {
      const { page } = now;
      await switchOn(now);
      await page.getByRole('switch', { name: 'Quiet hours' }).first().click();
      await page.getByLabel('To', { exact: true }).fill('06:15');
      await page.getByRole('button', { name: 'Send a test' }).first().click();
      await page.getByText('Did it arrive?').waitFor();
      await page.getByText('Did it arrive?').scrollIntoViewIfNeeded();
    },
  },
  {
    name: 'notify-quiet-same', set: { path: APP, init: allowed, pcs },
    do: async (now) => {
      const { page } = now;
      await switchOn(now);
      await page.getByRole('switch', { name: 'Quiet hours' }).first().click();
      await page.getByLabel('From', { exact: true }).fill('06:15');
      await page.getByLabel('To', { exact: true }).fill('06:15');
      await page.evaluate(() => document.activeElement.blur());        // a marked part of a time field is the browser's own colours
      await see('two different times')(now);
    },
  },
  { name: 'notify-away', set: { path: APP, init: allowed, pcs: { mercy: { online: false }, girni: { online: false } } }, do: see('No PC answers just now') },
  { name: 'notify-blocked', set: { path: APP, init: blocked, pcs }, do: see('Notifications are blocked') },
  { name: 'notify-locked', set: { path: APP, init: allowed, pcs: { ...pcs, girni: { acts: push, unlocked: false } } }, do: see('Unlock girni to see') },
  { name: 'app-telegram', set: { door: 'tg', path: APP }, do: see('Here the chat tells you') },
  { name: 'app-iphone', set: { path: APP, size: 'phone', agent: IPHONE }, do: see('An iPhone or iPad gives') },
  { name: 'app-iphone-inside', set: { path: APP, size: 'phone', agent: IPHONE.replace(/ Version\/.*/, ' Mobile/15E148 Instagram 400.0') }, do: see('in Safari first') },
  { name: 'offer-install', set: { init: offers, pcs }, wait: 1500, do: see('Opens like an app') },
  { name: 'offer-iphone', set: { size: 'phone', agent: IPHONE, pcs }, wait: 1500, do: see('Add to Home Screen') },
  { name: 'offer-notify', set: { init: both, pcs }, wait: 1500, do: see('Shall your PCs') },
];
