// A built page in the installed Chrome with fake PCs behind it: no server, no network. Everything ends with `close()`.
// The fake PCs check signatures, seals and PINs as contracts 5 to 7 say, so what is seen here went through the real handshake.
import { chromium } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { extname, join } from 'node:path';
import { unb64u } from '../src/core/lib/bytes.ts';
import { FakePc } from '../src/core/testing/fakePc.ts';
import { acts, CAPS, topics } from '../src/core/testing/fixtures.ts';
import { readRegistry } from '../src/core/testing/registry.mjs';

const TYPES = {
  '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2',
  '.woff': 'font/woff', '.json': 'application/json', '.webmanifest': 'application/manifest+json',
};

/** `touch`: a phone or tablet. */
export const SIZES = {
  phone: { width: 390, height: 844, touch: true }, laptop: { width: 1280, height: 800 }, desk: { width: 1440, height: 900 },
};

const THEMES = {
  light: {
    bg_color: '#ffffff', secondary_bg_color: '#f0f0f0', section_bg_color: '#ffffff', text_color: '#222222', hint_color: '#a8a8a8', link_color: '#2678b6',
    header_bg_color: '#ffffff', destructive_text_color: '#cc2929', section_separator_color: '#d9d9d9', button_color: '#50a8eb', button_text_color: '#ffffff',
  },
  dark: {
    bg_color: '#17212b', secondary_bg_color: '#0e1621', section_bg_color: '#17212b', text_color: '#f5f5f5', hint_color: '#708499', link_color: '#6ab3f3',
    header_bg_color: '#17212b', destructive_text_color: '#ec3942', section_separator_color: '#111921', button_color: '#5288c1', button_text_color: '#ffffff',
  },
};

/** The headers of the door (contracts 4), so that a page that breaks its own policy breaks here too. */
function headers(path, pcs) {
  const hosts = pcs.flatMap(({ host }) => [`https://${host}`, `wss://${host}`]).join(' ');
  const frame = path.startsWith('/tg/') ? 'https://web.telegram.org' : '\'none\'';
  return {
    'Content-Security-Policy': `default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; `
      + `font-src 'self'; connect-src 'self' ${hosts}; worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors ${frame}`,
    'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
  };
}

/** The version of the page itself (shell/newBuild.ts): with another one in `config.json` the app says that there is a new one. */
const BUILD = JSON.parse(readFileSync(new URL('../../changes.json', import.meta.url), 'utf8'))[0].build;

let registry;
let browser;

/**
 * @param {object} set  `dist` the built folder; `door` 'web' or 'tg'; `size` of SIZES; `theme` 'light' or 'dark'; `page` the PC that delivers the page;
 *   `pcs` per name: options of FakePc, plus `paired`, `unlocked` and `online` (all true); `path` where the app starts, e.g. ['mercy', 'files'];
 *   `config` stands over `config.json`; `agent` is another browser; `init` runs in the page before its own script
 */
export async function stage({ dist, door = 'web', size = 'phone', theme = 'light', page: from, pcs: given = {}, path = [], caa = false, reducedMotion, config = {}, agent, init }) {
  registry ??= readRegistry();
  browser ??= chromium.launch({ channel: 'chrome' });          // the promise: several stages that begin together share one
  const { width, height, touch: phone = false, scale = 2 } = SIZES[size] ?? size;
  const context = await (await browser).newContext({
    viewport: { width, height }, colorScheme: theme, deviceScaleFactor: scale, hasTouch: phone, isMobile: phone, reducedMotion,
    ...(phone ? { userAgent: 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36' } : {}),
    ...(agent ? { userAgent: agent } : {}),
  });
  const own = registry.pcs.find(({ name }) => name === (from ?? registry.pcs[0].name));
  const fakes = {};
  for (const pc of registry.pcs) {
    const { paired = true, unlocked = true, online = true, ...options } = given[pc.name] ?? {};
    const fake = await new FakePc({
      pc, actions: registry.actions[pc.name], caa, burst: 40, ...options, caps: { ...CAPS[pc.name], ...options.caps },
      topics: { ...topics(pc.shared), ...options.topics }, acts: { ...acts, ...options.acts },
    }).start();
    fakes[pc.name] = Object.assign(fake, { online, set: { paired, unlocked } });
  }
  const problems = [];
  context.on('console', (message) => { if (['error', 'warning'].includes(message.type())) problems.push(message.text()); });
  context.on('weberror', (error) => problems.push(String(error.error())));
  await context.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (!registry.pcs.some(({ host }) => host === url.host)) return route.abort();
    if (url.pathname === '/healthz') return route.fulfill({ contentType: 'text/html', body: 'ok' });
    if (url.pathname === '/config.json') return route.fulfill({ json: { pc: own.name, build: BUILD, bot: 'ajays_pc_bot', caa, pcs: registry.pcs.map((pc) => ({ ...pc, ...(given[pc.name]?.system ? { system: given[pc.name].system } : {}) })), ...config } });
    const file = url.pathname.endsWith('/') ? `${url.pathname}index.html` : url.pathname;
    try {
      return route.fulfill({ body: readFileSync(join(dist, file)), contentType: TYPES[extname(file)] ?? 'text/plain', headers: headers(url.pathname, registry.pcs) });
    } catch {
      return route.fulfill({ status: 404, body: '' });
    }
  });
  await context.routeWebSocket(/\/ws\/rpc$/, (socket) => {
    const fake = Object.values(fakes).find(({ pc }) => pc.host === new URL(socket.url()).host);
    if (!fake?.online) { socket.close({ code: 1011 }); return; }
    const client = fake.accept((text) => socket.send(text), (code) => socket.close({ code: code === 1006 ? 1011 : code }), door === 'tg');
    socket.onMessage((text) => client.receive(String(text)));
    socket.onClose(() => client.ended());
  });
  const page = await context.newPage();
  page.setDefaultTimeout(6000);  if (door === 'tg') await page.addInitScript(telegram, { theme: THEMES[theme] });
  await pair(page, own, fakes);
  if (init) await page.addInitScript(init);
  if (path.length) await page.addInitScript((first) => { if (!history.state) history.replaceState({ path: first, depth: 0 }, ''); }, path);
  const launch = new URLSearchParams({
    tgWebAppData: 'user=%7B%22id%22%3A1%2C%22first_name%22%3A%22Ajay%22%7D&auth_date=1&signature=x&hash=x', tgWebAppVersion: '9.6',
    tgWebAppPlatform: phone ? 'android' : 'tdesktop', tgWebAppThemeParams: JSON.stringify(THEMES[theme]),
  });
  await page.goto(`https://${own.host}${door === 'tg' ? `/tg/#${launch}` : '/'}`);
  await page.waitForSelector('#root > *');  await page.evaluate(() => document.fonts.ready);
  return { page, pcs: fakes, problems, close: () => context.close() };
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
    if (fake.set.unlocked) device.until = Date.now() / 1000 + 27 * 60;
  }
}

/** Telegram's side of its own script: it answers what the app asks of the client. One place for a fingerprint token. */
function telegram() {
  const events = window.telegramEvents = [];
  const phone = /Android/.test(navigator.userAgent);
  const bio = window.telegramBio = { token: '', access: true, finger: true };
  const answer = (type, data) => setTimeout(() => window.Telegram.WebView.receiveEvent(type, data), 0);
  const info = () => answer('biometry_info_received', { available: phone, type: 'finger', access_requested: true, access_granted: bio.access, token_saved: Boolean(bio.token), device_id: 'x' });
  window.TelegramWebviewProxy = {
    postEvent: (type, data) => {
      const args = data ? JSON.parse(data) : null;
      events.push([type, args]);
      if (type === 'web_app_biometry_get_info') info();
      if (type === 'web_app_biometry_request_auth') answer('biometry_auth_requested', bio.finger ? { status: 'authorized', token: bio.token } : { status: 'failed' });
      if (type === 'web_app_biometry_update_token') { bio.token = args.token; answer('biometry_token_updated', { status: args.token ? 'updated' : 'removed' }); }
      if (type === 'web_app_open_popup') window.telegramPopup = args;
    },
  };
}
