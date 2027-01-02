// A built page in the installed Chrome with fake PCs behind it: no server, no network. Everything ends with `close()`.
// The fake PCs check signatures, seals and PINs as contracts 5 to 7 say, so what is seen here went through the real handshake.
import { chromium } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { extname, join } from 'node:path';
import { unb64u } from '../src/core/lib/bytes.ts';
import { FakePc } from '../src/core/testing/fakePc.ts';
import { acts, CAPS, topics } from '../src/core/testing/fixtures.ts';
import { readRegistry } from '../src/core/testing/registry.mjs';
import { chrome } from './chrome.mjs';
import { listOf, pcsTopic } from './stagePcs.mjs';
import { FRAMES, telegram, THEMES } from './telegramStage.mjs';

export { telegram };

const TYPES = {
  '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2',
  '.woff': 'font/woff', '.json': 'application/json', '.webmanifest': 'application/manifest+json',
};

/** `touch`: a phone or tablet. `narrow` and `wide`: the window of Telegram Desktop and Web, as it opens and enlarged. */
export const SIZES = {
  phone: { width: 390, height: 844, touch: true }, laptop: { width: 1280, height: 800 }, desk: { width: 1440, height: 900 },
  narrow: { width: 384, height: 660 }, wide: { width: 780, height: 880 },
};

/** What the door serves besides `config.json` (contracts 4, vpc/door/files.go): a page that needs anything else has to miss it here too. */
const SERVED = /^\/(tg\/|sw\.js|manifest\.webmanifest|offline\.html|vendor\/telegram-web-app\.js|(assets|fonts|icons)\/.+)?$/;

/** The headers of the door (contracts 4, vpc/door/web.go), so that a page that breaks its own policy breaks here too. */
function headers(path, pcs) {
  const always = { 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer' };
  if (path !== '/' && path !== '/tg/') return always;
  const hosts = ['https', 'wss'].flatMap((way) => pcs.map(({ host }) => `${way}://${host}`)).join(' ');
  const frame = path === '/tg/' ? 'https://web.telegram.org https://webk.telegram.org https://weba.telegram.org' : '\'none\'';
  return {
    ...always,
    'Content-Security-Policy': `default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; `
      + `font-src 'self'; connect-src 'self' ${hosts}; worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors ${frame}`,
    ...(path === '/' ? { 'Cross-Origin-Opener-Policy': 'same-origin' } : {}),
  };
}

/** The version of the page itself (shell/newBuild.ts): with another one in `config.json` the app says that there is a new one. */
const BUILD = JSON.parse(readFileSync(new URL('../../changes.json', import.meta.url), 'utf8'))[0].build;

let registry;
let browser;

/**
 * @param {object} set  `dist` the built folder; `door` 'web' or 'tg'; `size` of SIZES; `theme` 'light' or 'dark'; `page` the PC that delivers the page;
 *   `list` the PCs that there are (stagePcs.mjs), else those of pcs.json; `pcs` per name: options of FakePc, plus `paired`, `unlocked`, `online`
 *   (all true) and `looks` (a browser that only signed in); `frame` one of Telegram's clients (telegramStage.mjs); `path` where the app
 *   starts, e.g. ['mercy', 'files']; `config` stands over `config.json`; `agent` is another browser; `init` runs in the page before its own script
 */
export async function stage({ dist, door = 'web', frame, size = FRAMES[frame]?.window ?? 'phone', theme = 'light', list, page: from, pcs: given = {}, path = [], caa = false, reducedMotion, config = {}, agent, init }) {
  registry ??= readRegistry();
  const there = listOf(list, registry);
  const stranger = [from, path[0], ...Object.keys(given)].find((name) => name !== undefined && !there.some((pc) => pc.name === name));
  if (stranger !== undefined) throw new Error(`there is no PC "${stranger}": the picture would show the usual state in place of the one that is meant`);
  if (frame !== undefined && !FRAMES[frame]) throw new Error(`there is no client "${frame}" of Telegram: ${Object.keys(FRAMES).join(', ')}`);
  browser ??= chromium.launch(chrome);          // the promise: several stages that begin together share one
  const { width, height, touch: phone = false, scale = 2 } = SIZES[size] ?? size;
  const client = FRAMES[frame]?.agent ?? (phone ? FRAMES.android.agent : undefined);
  const context = await (await browser).newContext({
    viewport: { width, height }, colorScheme: theme, deviceScaleFactor: scale, hasTouch: phone, isMobile: phone, reducedMotion,
    ...(agent ?? client ? { userAgent: agent ?? client } : {}),
  });
  const own = there.find(({ name }) => name === (from ?? there[0].name));
  const fakes = {};
  for (const pc of there) {
    const { paired = true, unlocked = true, online = true, looks = false, ...options } = given[pc.name] ?? {};
    // A PC that no file knows has what one of pcs.json has that is shared as it is.
    const like = registry.actions[pc.name] ? pc.name : registry.pcs.find((one) => one.shared === pc.shared).name;
    const caps = { ...(CAPS[pc.name] ?? { ...CAPS[like], wake: false }), ...options.caps };
    // As the agent does (handshake.py): without a desktop it reports none of its pages.
    const pages = caps.gnome === false ? registry.pages.filter((one) => !registry.desktop.includes(one)) : undefined;
    const fake = await new FakePc({
      pc, actions: registry.actions[like], levels: registry.topics, caa, burst: 40, pages, ...options, caps,
      topics: { ...topics(pc.shared), pcs: pcsTopic(there, pc), ...options.topics }, acts: { ...acts, ...options.acts },
    }).start();
    fakes[pc.name] = Object.assign(fake, { online, set: { paired, unlocked, looks } });
  }
  const [problems, errors] = [[], []];          // all that he should not see in the console, and what of it the page broke on
  context.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) problems.push(message.text());
    // The browser itself reports a connection that ends, and many a scene ends one.
    if (message.type() === 'error' && !/^(Failed to load resource: net::|WebSocket connection)/.test(message.text())) errors.push(message.text());
  });
  context.on('weberror', (error) => { problems.push(String(error.error())); errors.push(String(error.error())); });
  await context.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (!there.some(({ host }) => host === url.host)) return route.abort();
    if (url.pathname === '/healthz') return route.fulfill({ contentType: 'text/html', body: 'ok' });
    if (url.pathname === '/config.json') return route.fulfill({ json: { pc: own.name, build: BUILD, bot: 'ajays_pc_bot', caa, pcs: there.map((pc) => ({ ...pc, ...(given[pc.name]?.system ? { system: given[pc.name].system } : {}) })), ...config } });
    const file = url.pathname.endsWith('/') ? `${url.pathname}index.html` : url.pathname;
    if (!SERVED.test(url.pathname)) return route.fulfill({ status: 404, body: 'not found' });
    try {
      return route.fulfill({ body: readFileSync(join(dist, file)), contentType: TYPES[extname(file)] ?? 'text/plain', headers: headers(url.pathname, there) });
    } catch {
      return route.fulfill({ status: 404, body: '' });
    }
  });
  // Any other socket would go out to the real host; of two routes that fit, the later one answers.
  await context.routeWebSocket(/.*/, (socket) => socket.close());
  await context.routeWebSocket(/\/ws\/rpc$/, (socket) => {
    const fake = Object.values(fakes).find(({ pc }) => pc.host === new URL(socket.url()).host);
    if (!fake?.online) { socket.close({ code: 1011 }); return; }
    const client = fake.accept((text) => socket.send(text), (code) => socket.close({ code: code === 1006 ? 1011 : code }), door === 'tg');
    socket.onMessage((text) => client.receive(String(text)));
    socket.onClose(() => client.ended());
  });
  const page = await context.newPage();
  page.setDefaultTimeout(6000);
  const colours = (FRAMES[frame] ?? THEMES)[theme];
  if (door === 'tg') await page.addInitScript(telegram, { theme: colours, frame: FRAMES[frame] });
  await pair(page, own, fakes);
  if (init) await page.addInitScript(init);
  if (path.length) await page.addInitScript((first) => { if (!history.state) history.replaceState({ path: first, depth: 0 }, ''); }, path);
  const launch = new URLSearchParams({
    tgWebAppData: 'user=%7B%22id%22%3A1%2C%22first_name%22%3A%22Ajay%22%7D&auth_date=1&signature=x&hash=x', tgWebAppVersion: '9.6',
    tgWebAppPlatform: frame ?? (phone ? 'android' : 'tdesktop'), tgWebAppThemeParams: JSON.stringify(colours),
  });
  await page.goto(`https://${own.host}${door === 'tg' ? `/tg/#${launch}` : '/'}`);
  await page.waitForSelector('#root > *');  await page.evaluate(() => document.fonts.ready);
  return { page, pcs: fakes, problems, errors, close: () => context.close() };
}

export async function endStages() {
  await (await browser)?.close();
  browser = undefined;
}

/** Writes a key into the page's own database, as an earlier pairing would have, and tells the fake PCs about it. */
async function pair(page, own, fakes) {
  const wanted = Object.values(fakes).filter((fake) => fake.set.paired);
  if (!wanted.length) return;
  await page.goto(`https://${own.host}/healthz`);
  const pub = await page.evaluate(async (roots) => {
    const key = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify']);
    const raw = new Uint8Array(await crypto.subtle.exportKey('raw', key.publicKey));
    const id = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', raw)).slice(0, 8), (b) => b.toString(16).padStart(2, '0')).join('');
    const db = await new Promise((done, fail) => {
      const open = indexedDB.open('vpc', 1);
      open.onupgradeneeded = () => open.result.createObjectStore('keys');
      open.onsuccess = () => done(open.result);
      open.onerror = () => fail(open.error);
    });
    const tx = db.transaction('keys', 'readwrite');
    tx.objectStore('keys').put({ priv: key.privateKey, pub: raw }, 'device');
    for (const { host, root } of roots) tx.objectStore('keys').put({ device: id, rootPub: Uint8Array.from(root), own: true }, `pc:${host}`);
    await new Promise((done) => { tx.oncomplete = done; });
    db.close();
    return btoa(String.fromCharCode(...raw)).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
  }, wanted.map((fake) => ({ host: fake.pc.host, root: [...fake.root.pub] })));
  for (const fake of wanted) {
    const device = await fake.know(unb64u(pub));
    // A browser that only signed in: it may look, and every change asks for the phone (25.4).
    if (fake.set.looks) Object.assign(device, { control: false, look: Date.now() / 1000 + 3600, label: 'Chrome on Windows', phone: false });
    else if (fake.set.unlocked) device.until = Date.now() / 1000 + 27 * 60;
  }
}
