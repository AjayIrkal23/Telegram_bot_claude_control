// Files on their way, for fit.mjs and look.mjs: `scenes.mjs` of the area gives its disk (`scene`) and its long name. The queue is filled as he fills it.
const NOW = Math.round(Date.now() / 1000);
const DAY = 86_400;
const row = (id, more) => ({ id, dir: 'up', name: `${id}.jpg`, folder: '/home/mercy/Downloads', size: 2_202_010, done: 2_202_010, state: 'done', via: 'app', device: 'Ajay\'s phone', started: NOW - 400, ended: NOW - 300, ...more });
const cors = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'x-offset, content-type', 'Access-Control-Allow-Methods': 'GET, PUT', 'Access-Control-Expose-Headers': 'X-Sum' };
const room = { 'files.room': { free: 1.2e12, total: 2e12 } };
const never = () => new Promise(() => {});

/** The door keeps still after the first bytes, as a line does on which nothing moves. */
const started = { ...room, 'files.upload': { url: '/up/T', offset: 120_000, id: 'x' } };
const click = (page, name, exact = true) => page.getByRole('button', { name, exact }).first().click();
const mark = async (page, ...names) => { for (const name of names) await page.getByRole('checkbox', { name: `Select ${name}` }).first().click(); };
async function send(page, names, field = 'Files to send') {
  await page.route('**/up/**', never);
  await click(page, 'Add files or a folder');
  await page.getByLabel(field).setInputFiles(names.map((name) => ({ name, mimeType: 'application/octet-stream', buffer: Buffer.alloc(300_000, 1) })));
}
/** Puts files where `sw.js` puts those that another app shares. */
async function share(page, names) {
  await page.waitForTimeout(300);
  await page.evaluate(async (all) => {
    const db = await new Promise((done) => { const open = indexedDB.open('vpc-share', 1); open.onupgradeneeded = () => open.result.createObjectStore('files', { keyPath: 'id' }); open.onsuccess = () => done(open.result); });
    const action = db.transaction('files', 'readwrite');
    all.forEach((name, i) => action.objectStore('files').put({ id: String(i), at: i, name, type: 'image/jpeg', file: new File([new Uint8Array(900_000)], name) }));
    await new Promise((done) => { action.oncomplete = done; });
    db.close();
    window.dispatchEvent(new Event('focus'));
  }, names);
  await page.getByRole('heading', { name: /^Send \d/ }).waitFor();
}
/** What each fake PC has in its list; the source of a copy writes here what the page has asked of it. */
const lists = new WeakMap();
const copies = { transfers: (pc) => ({ rows: lists.get(pc) ?? [] }) };
async function copy({ page, pcs }, names, more) {
  await page.route('**/dl/**', (route) => {
    const query = new URL(route.request().url()).searchParams;
    lists.set(pcs.mercy, [row(query.get('copy'), { dir: 'down', peer: 'girni', state: 'running', folder: '/home/mercy', ended: undefined, files: Number(query.get('of')), files_done: 0, size: Number(query.get('all')), done: 0, over: '0', ...more })]);
    return route.fulfill({ headers: cors, json: { id: query.get('copy') } });
  });
  await mark(page, ...names);
  await click(page, 'Copy to girni');
  await page.getByRole('dialog').getByRole('button', { name: 'Copy to Downloads' }).click();
}

export const transferScenes = ({ scene, refused, LONG }) => {
  const EARLIER = { mercy: { rows: [
    row('a', { name: 'IMG_2031.jpg' }), row('b', { ended: NOW - 310 }), row('c', { ended: NOW - 320 }), row('zip', { dir: 'down', name: `${LONG.slice(0, -4)}.zip`, folder: '/home/mercy/CODE_FILES', size: undefined, done: 412_000_000, state: 'failed', code: 'cut', ended: NOW - 4000 }),
    row('film', { dir: 'down', name: 'film.mp4', state: 'waiting', size: 1.5e9, done: 9e8, started: NOW - 5000, ended: undefined }), row('chat', { via: 'chat', device: undefined, name: 'Photo 2025-12-23.jpg', folder: '/home/mercy/Downloads/From Telegram', ended: NOW - 7000 }),
    row('copy', { dir: 'down', peer: 'girni', name: 'recordings', files: 212, files_done: 210, state: 'failed', code: 'away', size: 48e9, done: 47e9, ended: NOW - DAY }),
    row('full', { name: LONG, state: 'failed', code: 'full', size: 9e11, done: 0, ended: NOW - 2 * DAY }), row('stop', { state: 'cancelled', name: 'notes.txt', done: 700_000, ended: NOW - 3 * DAY }),
  ] }, girni: { rows: [row('live', { name: 'backup of all cameras of the second floor.tar.gz', state: 'running', device: 'Chrome on Windows', size: 48e9, done: 12e9, ended: undefined }), row('g', { name: 'model.onnx', ended: NOW - 9000 })] } };
  const page = (name, more = {}) => scene(name, { at: ['transfers'], acts: room, ...more });
  const chat = { more: { caps: { chat: true } } };
  return [
    scene('send', { acts: started, then: async ({ page: p }) => { await click(p, 'Add files or a folder'); await p.getByRole('dialog').waitFor(); } }),
    scene('strip', { acts: started, then: async ({ page: p }) => { await send(p, [LONG, 'b.txt', 'c.zip']); await p.getByText('0 of 3 files on mercy').waitFor(); } }),
    scene('strip-paused', { acts: started, then: async ({ page: p }) => { await send(p, [LONG, 'b.txt']); await click(p, 'Pause'); await p.getByRole('button', { name: 'Go on' }).waitFor(); } }),
    scene('strip-offline', { acts: started, wait: 1800, then: async ({ page: p, pcs }) => { await send(p, [LONG, 'b.txt']); await p.getByText('0 of 2 files on mercy').waitFor(); pcs.mercy.online = false; pcs.mercy.drop(); } }),
    // The PC locks itself while the page still asks for addresses.
    scene('strip-locked', { acts: started, then: async ({ page: p, pcs }) => {
      let n = 0;
      pcs.mercy.options.acts['files.upload'] = () => { n += 1; if (n === 12) pcs.mercy.lock('idle'); return { url: `/up/T${n}`, offset: 0, id: `x${n}` }; };
      await send(p, Array.from({ length: 30 }, (_, i) => `photo ${i}.jpg`));
      await p.getByText(/ of 30 go on, the rest after the unlock$/).waitFor();
    } }),
    // Everything that can stand above the tabs at once: a job, the files, and what goes back by itself.
    scene('strip-with-all', { acts: started, set: { door: 'web' }, then: async ({ page: p, pcs }) => {
      await send(p, [LONG, 'b.txt']);
      await p.getByText('0 of 2 files on mercy').waitFor();
      pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' });
      await p.getByRole('button', { name: /Keep on/ }).waitFor();
      await p.waitForTimeout(600);                                            // after a change of the network the app connects anew
      pcs.mercy.send({ t: 'job', job: { id: 'j', title: 'Update Ubuntu', kind: 'updates.install', state: 'running', progress: 0.42, line: 'Unpacking linux-image-7.0.0-49-generic', started: 1, root: true } });
      await p.getByText('Update Ubuntu').waitFor();
    } }),
    scene('strip-full', { acts: { ...started, 'files.room': { free: 100_000, total: 2e12 } }, then: async ({ page: p }) => { await send(p, [LONG, 'b.txt']); await p.getByText('Not enough room on mercy', { exact: true }).waitFor(); } }),
    scene('taken', { acts: { ...room, 'files.upload': refused('exists', 'There is already something with that name.') }, then: async ({ page: p }) => { await send(p, [LONG, 'b.txt']); await p.getByRole('button', { name: 'Keep both' }).waitFor(); } }),
    page('transfers', { topics: { transfers: EARLIER.mercy }, both: { topics: { transfers: EARLIER.girni } }, then: async ({ page: p }) => p.getByText('model.onnx').waitFor() }),
    page('transfers-empty', { topics: { transfers: { rows: [] } }, both: { topics: { transfers: { rows: [] } } }, then: async ({ page: p }) => p.getByText('Nothing is on its way').waitFor() }),
    page('transfers-loading', { wait: 700 }),
    page('transfers-locked', { topics: { transfers: EARLIER.mercy }, both: { unlocked: false } }),
    page('transfers-offline', { topics: { transfers: EARLIER.mercy }, both: { online: false }, wait: 1800 }),
    page('transfers-again', { topics: { transfers: { rows: [row('up', { name: LONG, state: 'waiting', size: 5e9, done: 3.05e9, ended: undefined })] } }, then: async ({ page: p }) => p.getByText(/^Stopped at 61 %/).waitFor() }),
    scene('transfers-now', { acts: started, topics: { transfers: { rows: [] } }, then: async ({ page: p }) => { await send(p, [LONG, ...Array.from({ length: 29 }, (_, i) => `photo ${i}.jpg`)]); await p.getByText('0 of 30 files on mercy').click(); await p.getByRole('region', { name: 'To mercy' }).waitFor(); } }),
    scene('transfers-taken', { acts: { ...room, 'files.upload': refused('exists', 'There is already something with that name.') }, topics: { transfers: { rows: [] } }, then: async ({ page: p }) => {
      await send(p, [LONG, 'b.txt']); await click(p, 'Close'); await p.getByText('A name is taken').click(); await p.getByRole('region', { name: 'To mercy' }).waitFor();
    } }),
    scene('transfers-failed', { acts: { ...room, 'files.upload': refused('permission', 'You may not write in this folder.') }, topics: { transfers: { rows: [] } }, then: async ({ page: p }) => {
      await send(p, [LONG, 'b.txt']); await p.getByRole('region', { name: 'Transfers' }).getByRole('button').first().click(); await p.getByRole('region', { name: 'To mercy' }).waitFor();
    } }),
    scene('download-several', { then: async ({ page: p }) => { await mark(p, 'report.pdf', 'notes.txt', 'photos'); await click(p, 'Download'); await p.getByRole('dialog').waitFor(); } }),
    scene('marked-all', { ...chat, set: { init: canShare }, then: async ({ page: p }) => { await mark(p, 'report.pdf', 'notes.txt'); await p.getByRole('button', { name: 'Share…' }).waitFor(); } }),
    scene('share-out', { ...chat, set: { init: canShare }, acts: { 'files.download': { url: '/dl/T', name: 'x', id: 'd' } }, then: async ({ page: p }) => {
      await p.route('**/dl/**', (route) => route.fulfill({ headers: cors, body: Buffer.alloc(2_202_010) }));
      await mark(p, 'report.pdf'); await click(p, 'Share…'); await p.getByText(/, ready$/).waitFor();
    } }),
    scene('over', { both: { acts: room }, then: async ({ page: p }) => { await mark(p, 'report.pdf', 'photos'); await click(p, 'Copy to girni'); await p.getByRole('dialog').getByRole('listitem').or(p.getByText('No folder in here.')).first().waitFor(); }, set: { size: 'phone' } }),
    scene('over-locked', { both: { unlocked: false }, then: async ({ page: p }) => { await mark(p, 'report.pdf'); await click(p, 'Copy to girni'); await p.getByText('girni is locked.').last().waitFor(); }, set: { size: 'phone' } }),
    scene('copy', { set: { size: 'phone' }, acts: { 'files.download': { url: '/dl/T', name: 'x', id: 'd' } }, topics: copies, both: { acts: { ...room, 'files.upload': { url: '/up/A', offset: 0, id: 'u' } }, topics: { transfers: { rows: [] } } }, then: async (stage) => {
      await copy(stage, ['report.pdf', 'notes.txt', 'film.mp4', 'backup.tar.gz', 'backup'], { files_done: 2, over: '3', done: 3.2e9, now: 'backup.tar.gz' });
      await stage.page.getByText(/^2 of 4 files/).click(); await stage.page.getByRole('region', { name: 'mercy to girni' }).waitFor();
    } }),
    scene('copy-failed', { set: { size: 'phone' }, acts: { 'files.download': { url: '/dl/T', name: 'x', id: 'd' } }, topics: copies, both: { acts: { ...room, 'files.upload': { url: '/up/A', offset: 0, id: 'u' } }, topics: { transfers: { rows: [] } } }, then: async (stage) => {
      await copy(stage, ['report.pdf', 'notes.txt'], { files_done: 1, over: '1', state: 'failed', code: 'changed', left: [[1, 'changed']], done: 3e6, ended: NOW });
      await stage.page.getByRole('region', { name: 'Transfers' }).getByRole('button').first().click(); await stage.page.getByRole('region', { name: 'mercy to girni' }).waitFor();
    } }),
    // Both PCs side by side, where there is room for it.
    scene('both', { set: { size: 'desk' }, both: {}, then: async ({ page: p }) => { await p.getByRole('list', { name: /^Files in/ }).nth(1).waitFor(); await mark(p, 'report.pdf', 'photos'); await p.getByRole('button', { name: 'Copy to girni' }).waitFor(); } }),
    scene('both-locked', { set: { size: 'desk' }, both: { unlocked: false }, then: async ({ page: p }) => p.getByText('girni is locked.').waitFor() }),
    scene('both-offline', { set: { size: 'desk' }, both: { online: false }, wait: 1800 }),
    scene('share', { at: ['share'], both: {}, then: async ({ page: p }) => share(p, [LONG, ...Array.from({ length: 11 }, (_, i) => `IMG_20${i}.jpg`)]) }),
    scene('share-locked', { at: ['share'], more: { unlocked: false }, then: async ({ page: p }) => share(p, ['IMG_1.jpg']) }),
    scene('share-none', { at: ['share'] }),
    scene('chat-files', { at: ['chat-files'], ...chat, acts: { 'chat.files': { until: null } } }),
    scene('chat-files-until', { at: ['chat-files'], ...chat, acts: { 'chat.files': { until: NOW + 600 }, 'files.places': { rows: [{ id: 'home', name: 'Home', path: '/home/mercy' }], chat: ['/home/mercy/CODE_FILES/Reports of all cameras of the second floor', '/home/mercy/RLIPL'] } },
      then: async ({ page: p }) => p.getByRole('switch', { name: 'The chat may save in RLIPL' }).waitFor() }),
    scene('chat-files-locked', { at: ['chat-files'], more: { caps: { chat: true }, unlocked: false } }), scene('chat-files-none', { at: ['chat-files'], more: { caps: { chat: false } } }),
    scene('folder-chat', { ...chat, then: async ({ page: p }) => { await click(p, 'More about this folder'); await p.getByRole('switch', { name: 'Allow the chat to save here' }).waitFor(); } }),
  ];
};

/** This Chrome has no sheet for sharing. */
function canShare() {
  Object.defineProperty(navigator, 'canShare', { value: () => true });
  Object.defineProperty(navigator, 'share', { value: async () => {} });
}
