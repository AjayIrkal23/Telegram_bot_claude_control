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
/** `push.*` of one PC: it answers what the page has sent before. */
const push = (state = { kinds: null, quiet: '', sub: null }) => {
  const key = 'BAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQ';
  const get = () => ({ key, all, ...state });
  return {
    'push.get': get, 'push.off': () => { Object.assign(state, { kinds: null, sub: null }); return true; }, 'push.test': true,
    'push.set': ({ kinds, quiet = state.quiet }) => { Object.assign(state, { kinds, quiet, sub: 'there' }); return get(); },
  };
};
/** New for each window: `set` is read again every time. */
const given = () => ({ mercy: { acts: push() }, girni: { acts: push() } });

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
  { name: 'notify', set: { path: APP, init: allowed, get pcs() { return given(); } }, do: async (now) => { await switchOn(now); await see('Notifications on this')(now); } },
  {
    name: 'notify-quiet', set: { path: APP, init: allowed, get pcs() { return given(); } },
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
  { name: 'notify-blocked', set: { path: APP, init: blocked, get pcs() { return given(); } }, do: see('Notifications are blocked') },
  { name: 'notify-locked', set: { path: APP, init: allowed, get pcs() { return { mercy: { acts: push() }, girni: { acts: push(), unlocked: false } }; } }, do: see('Unlock girni to see') },
  { name: 'app-telegram', set: { door: 'tg', path: APP }, do: see('Here the chat tells you') },
  { name: 'app-iphone', set: { path: APP, size: 'phone', agent: IPHONE }, do: see('An iPhone or iPad gives') },
  { name: 'offer-install', set: { init: offers, get pcs() { return given(); } }, wait: 1500, do: see('Opens like an app') },
  { name: 'offer-iphone', set: { size: 'phone', agent: IPHONE, get pcs() { return given(); } }, wait: 1500, do: see('Add to Home Screen') },
  { name: 'offer-notify', set: { init: both, get pcs() { return given(); } }, wait: 1500, do: see('Shall your PCs') },
];
