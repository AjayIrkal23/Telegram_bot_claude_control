// The service worker of the browser door (contracts 19.7, 20.2). It keeps no page and no script of the app: those always come from the
// PC, so nobody is held on an old version, and it may take over at once. The page registers it once for each PC: scope `/` for the PC
// that serves the page, `/push/<name>/` for every other, which only receives notifications.

const CACHE = 'app-1';
const PATIENCE_MS = 8000;
const { pathname: SCOPE } = new URL(self.registration.scope);
const OTHER = SCOPE.match(/^\/push\/([^/]+)\/$/)?.[1];

// --- when the PC does not answer

const escape = (text) => String(text).replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);
const fresh = (path) => fetch(path, { cache: 'no-store', signal: AbortSignal.timeout(PATIENCE_MS) })
  .then((answer) => (answer.ok ? answer : Promise.reject(new Error(path))));

/** offline.html in its two forms, with the names of this PC and of the pages that are left; no script may run in it. */
async function keep() {
  const [template, config] = await Promise.all([fresh('/offline.html').then((a) => a.text()), fresh('/config.json').then((a) => a.json())]);
  const others = config.pcs.filter(({ name }) => name !== config.pc)
    .map(({ name, host }) => `<a href="https://${escape(host)}/">Open ${escape(name)}&#39;s page</a>`).join('');
  const page = (why) => new Response(
    template.replaceAll('%WHY%', why).replaceAll('%PC%', () => escape(config.pc)).replaceAll('%OTHERS%', () => others), {
      headers: {
        'Content-Type': 'text/html; charset=utf-8',
        'Content-Security-Policy': 'default-src \'none\'; style-src \'unsafe-inline\'; img-src \'self\'; base-uri \'none\'; form-action \'none\'',
      },
    });
  const cache = await caches.open(CACHE);
  await Promise.all([
    cache.put('/offline/silent', page('silent')), cache.put('/offline/no-network', page('no-network')),
    cache.put('/offline/pc', new Response(config.pc)),
  ]);
}

async function pageOrOffline(request) {
  // Given up means ended: requests that hang on would soon hold every connection to this PC, also when it is back. The limit is for the
  // first answer only, a page that comes slowly may come.
  const limit = new AbortController();
  const timer = setTimeout(() => limit.abort(), PATIENCE_MS);
  let asked = request;
  try { asked = new Request(request, { signal: limit.signal }); } catch { /* a browser that does not allow it asks without a limit */ }
  try {
    return await fetch(asked);
  } catch {
    const kept = await caches.match(navigator.onLine ? '/offline/silent' : '/offline/no-network').catch(() => undefined);
    return kept ?? fetch(request);
  } finally {
    clearTimeout(timer);
  }
}

// --- shared from another app: kept here until the page has asked where it goes to (contracts 22.2)

const MOST = 200;
const DAY_MS = 86_400_000;

function store(work) {
  return new Promise((done, fail) => {
    const open = indexedDB.open('vpc-share', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('files', { keyPath: 'id' });
    open.onerror = () => fail(open.error);
    open.onsuccess = () => {
      const change = open.result.transaction('files', 'readwrite');
      change.oncomplete = () => { open.result.close(); done(); };
      change.onerror = change.onabort = () => { open.result.close(); fail(change.error); };
      work(change.objectStore('files'));
    };
  });
}

/** What lies there for a day goes, and of too many the oldest. */
const tidy = (files) => {
  files.getAll().onsuccess = ({ target }) => target.result.sort((a, b) => b.at - a.at)
    .forEach(({ id, at }, i) => { if (i >= MOST || Date.now() - at > DAY_MS) files.delete(id); });
};

async function shared(request) {
  try {
    const form = await request.formData();
    const given = form.getAll('files').filter((one) => typeof one !== 'string').slice(0, MOST);
    const text = ['title', 'text', 'url'].map((name) => form.get(name)).filter(Boolean).join('\n');
    if (!given.length && text) given.push(new File([text], 'Shared text.txt', { type: 'text/plain' }));
    const at = Date.now();
    await store((files) => {
      for (const file of given) files.put({ id: crypto.randomUUID(), at, name: file.name, type: file.type, file });
      tidy(files);
    });
  } catch { /* no room, or no form: the page then has nothing to ask about */ }
  return Response.redirect('/?view=share', 303);
}

if (!OTHER) {
  self.addEventListener('fetch', (event) => {
    const { request } = event;
    const { pathname } = new URL(request.url);
    if (request.mode !== 'navigate') return;                  // everything else goes past the worker untouched
    if (request.method === 'POST' && pathname === '/share') event.respondWith(shared(request));
    else if (request.method === 'GET' && pathname === '/') event.respondWith(pageOrOffline(request));
  });
}

// --- notifications

/** The PC that sends: from the scope, so no PC can speak in the name of another. */
const sender = async () => (OTHER ? decodeURIComponent(OTHER) : (await caches.match('/offline/pc'))?.text());

/** Only an address of this page; anything else opens Home. */
function inside(address) {
  try {
    const at = new URL(address ?? '/', self.location.origin);
    if (at.origin === self.location.origin && at.pathname === '/') return at.href;
  } catch { /* no address at all */ }
  return `${self.location.origin}/`;
}

const windows = async () => (await self.clients.matchAll({ type: 'window', includeUncontrolled: true }))
  .filter(({ url }) => new URL(url).pathname === '/');

/** Always shows something: Safari ends a subscription that shows nothing. */
async function show(data) {
  let said = {};
  try { said = data.json().notification ?? {}; } catch { /* shown without its words */ }
  const pc = await sender().catch(() => undefined) ?? said.title ?? 'Docketrun Assist';
  const quiet = said.silent === true || (await windows()).some(({ visibilityState }) => visibilityState === 'visible');
  const actions = Array.isArray(said.actions) ? said.actions.slice(0, 1) : [];
  await self.registration.showNotification(pc, {
    body: said.body ?? 'Something happened. Open the app to see it.', lang: 'en', silent: quiet,
    tag: `${pc}:${String(said.tag ?? 'news').replace(/^[^:]*:/, '')}`, timestamp: said.timestamp,
    icon: `/icons/${encodeURIComponent(pc)}-192.png`, badge: '/icons/badge-96.png',
    actions: actions.map(({ action, title }) => ({ action, title })),
    data: { '': inside(said.navigate), ...Object.fromEntries(actions.map(({ action, navigate }) => [action, inside(navigate)])) },
  });
}

/** Whether the page in this window has taken the message. The offline page has no script, and one that is just loading does not listen yet. */
const heard = (client, message, patience) => new Promise((done) => {
  const { port1, port2 } = new MessageChannel();
  port1.onmessage = () => done(true);
  setTimeout(() => done(false), patience);
  client.postMessage(message, [port2]);
});

/** Goes to the page in the window that is open, without loading it anew; without one it opens a window. */
async function open(to) {
  const all = await windows();
  const best = all.find(({ focused }) => focused) ?? all.find(({ visibilityState }) => visibilityState === 'visible') ?? all[0];
  if (!best) return self.clients.openWindow(to);
  // A tap permits one step for about a second: to the front, or a new window. Only the worker of the PC that serves the page may also
  // move the window, so another one waits for the answer first. It cannot do so for a window in the back, which may sleep until it is in front.
  const answer = heard(best, { t: 'open', to }, OTHER ? 800 : 3000);
  if (OTHER && best.visibilityState === 'visible' && !await answer) return self.clients.openWindow(to);
  await best.focus().catch(() => {});
  return OTHER || await answer ? undefined : best.navigate(to).catch(() => {});
}

self.addEventListener('push', (event) => event.waitUntil(show(event.data)));
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const { data } = event.notification;
  event.waitUntil(open(inside(data?.[event.action] ?? data?.[''])));
});

// --- this file itself

self.addEventListener('install', (event) => {
  self.skipWaiting();
  if (!OTHER) event.waitUntil(keep());
});

self.addEventListener('activate', (event) => event.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name);
  await self.clients.claim();
})()));

// The page has seen another version of itself: the names and addresses may be new too.
self.addEventListener('message', (event) => {
  if (event.data?.t === 'renew' && !OTHER) event.waitUntil(keep().catch(() => {}));
});
