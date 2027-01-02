// The frame, the questions, the search, Paired devices, Activity, This app and the kit in every state that can be.
import { button, held, typePin } from '../../scripts/hands.mjs';
import { FILES } from '../../scripts/scenes.mjs';
import { scenes as overview } from '../../src/areas/overview/scenes.mjs';
import { scenes as system } from '../../src/areas/system/scenes.mjs';
import { scenes as terminal } from '../../src/areas/terminal/scenes.mjs';
import { pcsTopic, peer } from '../../scripts/stagePcs.mjs';
import { ROWS } from '../../src/core/testing/fixtures.ts';
import { finger, givesCode, named, opened, whole } from './login.mjs';
import { two } from './pcs.mjs';

export const only = [
  'home', 'home-full', 'home-one-shared-browser', 'windows-page', 'page-locked', 'hold', 'question', 'change', 'change-covered', 'change-count', 'ask', 'settings', 'paired', 'activity', 'app',
  'app-browser', 'search', 'search-empty', 'job', 'reconnecting', 'rail', 'laptop', 'activity-empty', 'activity-loading', 'activity-error', 'activity-long', 'paired-loading', 'paired-empty',
  'paired-refused', 'question-long', 'refusal-long', 'hold-long', 'search-none', 'unstarted', 'lock-all', 'turn-off', 'silent', 'paired-locked', 'paired-one', 'change-applying', 'change-long',
  'ask-pin', 'ask-show', 'new-version', 'new-version-telegram', 'new-version-waits', 'new-version-app', 'notify', 'notify-quiet', 'notify-quiet-same', 'notify-away', 'notify-blocked',
  'notify-locked', 'app-telegram', 'app-iphone', 'app-iphone-inside', 'offer-install', 'offer-iphone', 'offer-notify', 'login', 'login-wrong', 'login-looks', 'login-sheet', 'login-first-control',
  'login-unlock', 'connect-named', 'unlock-no-pin', 'unlock-waits', 'unlock-fingerprint', 'unlock-passkey', 'new-pin', 'header-five', 'no-desktop-page',
];

const DESK = 'the page shows nothing of a desktop';
const NEVER_EMPTY = 'the page has always its own rows';
export const impossible = {
  'paired:no-desktop': DESK, 'activity:no-desktop': DESK, 'app:no-desktop': DESK, 'app:empty': NEVER_EMPTY,
  'search-box:no-desktop': 'the search has no part of a desktop: pages that a PC lacks are left out of the results (search.test.tsx)',
};

const at = (id, name = 'mercy') => [name, 'settings', id];
const turnTo = (page, path) => page.evaluate((to) => { history.pushState({ path: to, depth: 1 }, ''); dispatchEvent(new PopStateEvent('popstate', { state: history.state })); }, path);
const never = () => new Promise(() => {});
const off = async (page, { pcs, settle }) => {
  for (const fake of Object.values(pcs)) { fake.online = false; fake.drop(); }
  await settle();
  await page.waitForTimeout(2200);
};
const looking = (text) => named('search-box', async (page) => {
  await page.getByRole('button', { name: /^Search/ }).first().click();
  await page.getByRole('searchbox').fill(text);
  await page.waitForTimeout(400);
});
const broken = (code, msg) => () => { throw { code, msg }; };
/** A scene that breaks the page on purpose: the error of that is no finding, one that comes later is. */
const breaks = (set, then) => opened({ ...set, init: '{ const { error } = console; console.error = () => {}; window.loud = () => { console.error = error; }; }' },
  async (page, world) => { await then(page, world); await page.evaluate(() => window.loud()); });
/** On the page of another area, which `scripts/fit.mjs` does not build when it measures the core: there is nothing to do there then. */
const MISSING = /^There is no such page on/;
const onItsPage = (then = async () => {}) => async (page, world) => { await world.settle(); if (!await page.getByText(MISSING).count()) await then(page, world); };
/** A scene of another area that shows a part of the kit: its `set` and what it does. `size`: only there is that part drawn. */
const other = (list, name, size) => {
  const scene = list.find((one) => one.name === name);
  return Object.assign(onItsPage(async (page, world) => scene.do?.({ page, pcs: world.pcs })), { set: { ...scene.set, ...(size && { size }) }, wait: scene.wait });
};
const DISKS = overview.find(({ name }) => name === 'disks').set.pcs.mercy.topics;
/** A page that is nothing but the rows of a panel. */
const rows = (answer, then) => opened({ door: 'tg', path: at('mouse'), pcs: { mercy: { acts: { 'settings.list': answer } } } }, onItsPage(then));
const silent = (page) => button(page, 'Try again').waitFor({ timeout: 20_000 });
const LOGIN = { set: true, user: 'ajay', since: 1_790_000_000, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null, belongs_to: null };
const web = (over) => ({ 'vpc.login.get': { ...LOGIN, ...over } });
const app = (over, set = {}) => ({ door: 'tg', path: at('app'), ...set, pcs: { mercy: { unlocked: false, ...over } } });
const words = async (page) => {
  await page.locator('dialog[open] input[name=username]').fill('ajay');
  for (const field of await page.locator('dialog[open] input[type=password]').all()) await field.fill('correct horse battery staple');
};

const SHOWS = { ...app(), list: ['mercy', 'attic'], pcs: { mercy: { unlocked: false, acts: web({ shows: ['attic.example.in'] }) }, attic: { unlocked: false } } };
const shows = async (page) => {
  await finger(page);
  await turnTo(page, at('paired', 'attic'));
  await finger(page);
  await turnTo(page, at('app'));
  await button(page, 'Show again').waitFor();
};
/** A browser that came in with the password. */
const signedIn = (id, label, control) => ({ id, label, door: 'web', phone: false, origin: 'https://pc.docketrun.in', browser: label, last_used: 1_790_000_000, this: false, control, login: { at: 1_790_000_000, used: 1_790_000_000 } });

export function states(from) {
  return whole(['app:finger', 'app:login-words', 'app:shows-asked', 'paired:finger', 'paired:approve'], {
    'paired:filled': opened({ door: 'tg', path: at('paired') }),
    'paired:loading': from('paired-loading'),
    'paired:empty': from('paired-empty'),
    'paired:error': from('paired-refused'),
    'paired:offline': opened({ door: 'tg', path: at('paired') }, off),
    'paired:locked': from('paired-locked'),
    'paired:shared': from('paired'),
    'activity:filled': from('activity'),
    'activity:loading': from('activity-loading'),
    'activity:empty': from('activity-empty'),
    'activity:error': from('activity-error'),
    'activity:offline': opened({ door: 'tg', path: at('activity') }, off),
    'activity:locked': opened({ door: 'tg', path: at('activity'), pcs: { mercy: { unlocked: false } } }),
    'activity:shared': opened({ door: 'tg', path: at('activity', 'girni') }),
    'app:filled': from('app'),
    'app:loading': opened({ door: 'tg', path: at('app'), pcs: { mercy: { acts: { 'vpc.login.get': never } } } }),
    'app:error': opened({ door: 'tg', path: at('app'), pcs: { mercy: { acts: { 'vpc.login.get': broken('failed', 'The login of mercy could not be read.') } } } }),
    'app:offline': opened({ door: 'tg', path: at('app') }, off),
    'app:locked': opened({ door: 'tg', path: at('app'), pcs: { mercy: { unlocked: false } } }),
    'app:shared': opened({ door: 'tg', path: at('app', 'girni') }),
    'search-box:filled': from('search'),
    'search-box:loading': opened({ door: 'tg', pcs: { mercy: { acts: { 'settings.index': never } }, girni: { acts: { 'settings.index': never } } } }, looking('motion')),
    'search-box:empty': from('search-none'),
    'search-box:error': opened({ door: 'tg', pcs: { mercy: { acts: { 'settings.index': broken('failed', '') } } } }, looking('re')),
    'search-box:offline': opened({ door: 'tg', pcs: { girni: { online: false } } }, looking('re')),
    'search-box:locked': opened({ door: 'tg', pcs: { mercy: { unlocked: false } } }, looking('re')),
    'search-box:shared': opened({ door: 'tg', list: ['girni'], page: 'girni' }, looking('re')),
    'search-box:setting': opened({ door: 'tg' }, looking('animations')),              // its switch stands beside it
    // Parts of the kit that no page of the core has, on the page of another area.
    'kit:rows': rows(ROWS),
    'kit:rows-changed': rows(ROWS.map((row) => ({ ...row, default: false }))),
    'kit:rows-error': rows(broken('failed', 'The settings of mercy could not be read.')),
    'kit:rows-silent': rows(never, silent),
    'kit:lists': rows([
      { id: 'fonts', label: 'Fonts', kind: 'list', value: ['f1'], options: Array.from({ length: 12 }, (_, i) => ({ v: `f${i + 1}`, label: `Font ${i + 1}` })) },
      { id: 'folders', label: 'Folders', kind: 'list', value: ['/home'] },
    ]),
    'kit:quick': other(overview, 'overview'),
    'kit:list': other(system, 'processes'),
    'kit:keys': other(terminal, 'shell', 'phone'),
    // Questions that want the PIN: with the fingerprint the hold is enough.
    'app:finger': opened(app(), finger),
    'app:login-none': opened(app({ acts: web({ set: false, user: null }) }), finger),
    'app:login-held': opened(app({ acts: web({ hold: true }) }), finger),
    'app:login-words': opened(app({ acts: web({ set: false, user: null }) }), async (page) => {
      await finger(page);
      await button(page, 'Set name and password').click();
      await words(page);
    }),
    'app:login-door': opened(app({ acts: { ...web({ closed_until: 4_000_000_000 }), 'vpc.login.allow': { asking: true, until: 1_790_000_000, code: '12345678' } } }), finger),
    'app:pin-again': opened(app(), async (page) => {
      await finger(page);
      await page.getByText('Change the PIN').click();
      await typePin(page, '135791');
      await button(page, 'Next').click();
      await typePin(page, '135791');
    }),
    'app:silent': opened({ door: 'tg', path: at('app'), pcs: { mercy: { acts: { 'vpc.login.get': never } } } }, silent),
    'app:no-pin': opened({ door: 'tg', path: at('app'), pcs: { mercy: { pin: null, unlocked: false } } }),
    'app:looks': opened({ path: at('app'), pcs: { mercy: { looks: true } } }),
    // The other PC asks for a proof of its own: the fingerprint is switched on for both.
    'app:shows': opened(SHOWS, shows),
    'app:shows-asked': opened(SHOWS, async (page) => { await shows(page); await button(page, 'Show again').click(); await held(page).waitFor(); }),
    'app:browsers': opened({ door: 'tg', path: at('app'), pcs: { mercy: { topics: { devices: { browser_door: true, rows: [signedIn('b1', 'Chrome on Windows', true), signedIn('b2', 'Firefox on Linux', false)] } } } } }, async (page) => {
      await page.getByText('Sign out everywhere').scrollIntoViewIfNeeded();
    }),
    // The browser offers to install the page; what its own question says is not ours.
    'app:install': opened({ path: at('app'), init: `window.addEventListener('load', () => { setTimeout(() => { window.dispatchEvent(Object.assign(new Event('beforeinstallprompt'),
      { prompt: async () => { window.asksToInstall = true; }, userChoice: Promise.resolve({ outcome: 'dismissed' }) })); }, 50); });` }, async (page) => { await button(page, 'Install').scrollIntoViewIfNeeded(); }),
    'activity:silent': opened({ door: 'tg', path: at('activity'), pcs: { mercy: { acts: { 'vpc.audit': never } } } }, silent),
    // In a browser the question stands in a sheet; Telegram asks it in a window of its own.
    'activity:job': opened({ path: at('activity'), pcs: { mercy: { topics: { jobs: { rows: [{ id: 'j1', title: 'Copy photos', kind: 'files.copy', state: 'running', progress: 0.4, line: '', started: Math.floor(Date.now() / 1000) - 90, root: false }] } } } } }, async (page) => {
      await page.getByText('Copy photos').waitFor();
    }),
    // A browser that was in the app before: the scene `unstarted` is one that never was, and can name no PC.
    'frame:unstarted-named': opened({ init: `localStorage.setItem('vpc.pcs', JSON.stringify([{ name: 'mercy', host: location.host }, { name: 'girni', host: 'pc-girni.docketrun.in' }]));
      const real = window.fetch; window.fetch = (url, ...rest) => (url === '/config.json' ? Promise.reject(new TypeError('offline')) : real(url, ...rest));` },
    async (page) => { await page.getByText('mercy does not answer').waitFor(); }),
    // The frame when something is wrong with the page itself, with a part of it, or with the way to the PC.
    'frame:broken': breaks({ path: at('paired') }, async (page, { pcs }) => { pcs.mercy.send({ t: 'job', job: { id: 'j1', title: {}, kind: 'files.copy', state: 'running', progress: 0.4, line: '', started: 1, root: false } }); await page.getByText('This page does not start.').waitFor(); }),
    'frame:stopped': breaks({ door: 'tg', path: ['mercy', 'overview', 'disks'], pcs: { mercy: { topics: { ...DISKS, slow: (fake) => (fake.mended ? DISKS.slow : { disks: [], temps: [] }) } } } }, onItsPage(async (page, { pcs: { mercy } }) => {
      await page.getByText('This page stopped').waitFor();
      mercy.mended = true;      // "Open it again" reads it anew
    })),
    'frame:not-loaded': breaks({ door: 'tg', path: at('app'), pcs: { mercy: { acts: FILES } } }, async (page) => {
      let lost = true;          // until the page has said so: "Load the app again" finds them again
      await page.context().route(/\/assets\/.*\.js$/, (route) => (lost ? route.abort() : route.fallback()));
      await turnTo(page, ['mercy', 'files']);
      await page.getByText('This page could not be loaded.').or(page.getByText(MISSING)).waitFor();
      lost = false;
    }),
    'frame:no-page': opened({ door: 'tg', path: at('nosuch') }),
    'frame:elsewhere': opened({ page: 'girni', config: { home: 'pc.docketrun.in' }, pcs: { girni: { paired: false }, mercy: { paired: false } } }, async (page) => {
      // The address that the page names belongs to no PC of the stage, which would refuse it: a page answers, so that the link is seen to lead there.
      await page.context().route('https://pc.docketrun.in/**', (route) => route.fulfill({ contentType: 'text/html', body: '<p>The address that the page names</p>' }));
    }),
    'frame:long-away': opened({ door: 'tg', path: at('paired') }, async (page, { pcs }) => {
      for (const fake of Object.values(pcs)) { fake.online = false; fake.drop(); }
      await page.evaluate(() => { const { now } = Date; Date.now = () => now() + 40_000; });             // half a minute without waiting for it
      await page.getByText('Still reconnecting').waitFor();
    }),
    // Another name for a PC while a change waits: the page may not load itself, and says so at the top.
    'frame:list-news': opened({
      path: at('paired'), pcs: { mercy: { topics: { pcs: (fake) => pcsTopic(two, two[0], { peers: [peer({ ...two[1], name: fake.renamed ? 'shed' : 'girni' })] }) } } },
      init: `const real = window.fetch; window.fetch = async (...given) => { const answer = await real(...given);
        return window.renamed && given[0] === '/config.json' ? new Response((await answer.text()).replaceAll('"name":"girni"', '"name":"shed"')) : answer; };`,
    }, async (page, { pcs: { mercy } }) => {
      mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: false, seconds_left: 600, state: 'pending', keep_act: 'change.keep_root' });
      await page.evaluate(() => { window.renamed = true; });
      mercy.renamed = true;
      mercy.drop();
      await page.getByText('girni is called shed now.').waitFor();
    }),
    'paired:finger': opened({ door: 'tg', path: at('paired'), pcs: { mercy: { unlocked: false, acts: givesCode } } }, finger),
    'paired:approve': opened({ door: 'tg', path: [...at('paired'), 'approve'], pcs: { mercy: { unlocked: false } } }, async (page) => {
      await finger(page);
      await page.getByLabel(/number that the browser/).fill('54567992');
    }),
  });
}
