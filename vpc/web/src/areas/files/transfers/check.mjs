// Files on their way in the installed Chrome, with real files of a disk: what a test without a browser cannot say. `check.mjs` of the area runs these.
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, truncateSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const MB = 1 << 20;
const sha = (data) => createHash('sha256').update(data);
/** The checksum of contracts 22.6, once more and by another library than the page uses. */
const sumOf = (data) => { const all = sha(''); const blocks = createHash('sha256'); for (let at = 0; at < data.length; at += 4 * MB) blocks.update(sha(data.subarray(at, at + 4 * MB)).digest()); return (data.length ? blocks : all).digest('hex'); };
const bytes = (size) => Buffer.from(Uint8Array.from({ length: size }, (_, i) => (i * 7 + (i >> 8)) & 255));
const cors = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'PUT, GET', 'Access-Control-Allow-Headers': 'x-offset, content-type', 'Access-Control-Expose-Headers': 'X-Sum' };

/** The door of a PC (contracts 15, 22.6) with a disk behind it. `breaks`: after how many bytes the line breaks; `spoils`: how many bodies arrive damaged. */
class Door {
  files = new Map(); parts = new Map(); names = new Map(); folders = []; asked = []; bodies = []; breaks = []; spoils = 0;
  acts = {
    'files.room': () => ({ free: 1e13, total: 2e13 }), 'files.mkdir': ({ path }) => { this.folders.push(path); return null; },
    'files.upload': (args) => { this.asked.push(args); const token = `T${this.names.size}`; this.names.set(token, args); return { url: `/up/${token}`, offset: this.parts.get(`${args.dir}/${args.name}`)?.length ?? 0, id: token }; },
  };
  async on(page) {
    await page.route('**/up/**', async (route) => {
      const request = route.request();
      if (request.method() === 'OPTIONS') { await route.fulfill({ status: 204, headers: cors }); return; }
      const url = new URL(request.url());
      const { dir, name, size } = this.names.get(url.pathname.slice(4));
      const [path, sum, offset] = [`${dir}/${name}`, url.searchParams.get('sum'), Number(request.headers()['x-offset'])];
      const say = (status, json) => route.fulfill({ status, headers: cors, json });
      let have = this.parts.get(path) ?? Buffer.alloc(0);
      let body = request.postDataBuffer() ?? Buffer.alloc(0);
      if (offset !== have.length) { await say(200, { offset: have.length }); return; }
      const cut = body.length ? this.breaks.shift() : undefined;
      if (cut !== undefined) body = body.subarray(0, cut);
      if (body.length) this.bodies.push(body.length);
      if (body.length && this.spoils) { this.spoils -= 1; body = Buffer.from(body); body[9] ^= 1; }
      have = Buffer.concat([have, body]);
      this.parts.set(path, have);
      if (cut !== undefined) { await route.abort('connectionreset'); return; }
      if (have.length < size || sum === 'later') { await say(200, { offset: have.length }); return; }
      this.parts.delete(path);
      if (sumOf(have) !== sum) { await say(422, { ok: false, code: 'failed', msg: 'Damaged', extra: { reason: 'sum' } }); return; }
      this.files.set(path, have);
      await say(200, { saved: path });
    });
  }
}

const parts = (stage, show, say) => {
  const open = async (dist, door, size = 'desk') => {
    const set = show('home');
    const { pcs } = set;
    Object.assign(pcs.mercy.acts, door.acts);
    const now = await stage({ ...set, pcs, door: 'web', size, dist });
    await door.on(now.page);
    await now.page.getByRole('button', { name: 'Add files or a folder' }).waitFor();
    return now;
  };
  // The time is for the way into the browser: a file of 40 MB takes longer than a click there, above all on a busy PC.
  const choose = async (page, field, files) => { await page.getByRole('button', { name: 'Add files or a folder' }).click(); await page.getByLabel(field, { exact: true }).setInputFiles(files, { timeout: 60_000 }); };
  const temp = () => { const base = join(homedir(), '.cache'); mkdirSync(base, { recursive: true }); return mkdtempSync(join(base, 'vpc-check-')); };

  /** Below and above the size up to which a file is counted before it leaves. */
  async function whole(dist) {
    for (const [name, size, breaks, spoils] of [['a file whose line broke twice', 5 * MB, [1_300_007, 900_001], 0], ['a file of 40 MB whose line broke', 40 * MB, [17 * MB + 5], 0], ['a file that was damaged on the way', 3 * MB, [], 1]]) {
      const door = Object.assign(new Door(), { breaks: [...breaks], spoils });
      const now = await open(dist, door);
      const data = bytes(size);
      await choose(now.page, 'Files to send', { name: 'film ☂.mp4', mimeType: 'video/mp4', buffer: data });
      await now.page.getByText('film ☂.mp4 is on mercy.').waitFor({ timeout: 30_000 });
      const there = door.files.get('/home/mercy/film ☂.mp4');
      say(there && sumOf(there) === sumOf(data), `${name} arrives whole`, `bodies of ${door.bodies.join(', ')} bytes`);
      await now.close();
    }
  }

  /** A folder of the disk, let go over the page and chosen: three levels, names that are no words, an empty folder, a link that leads out of it. */
  async function folder(dist) {
    const base = temp();
    try {
      const names = ['a b.txt', '-rf *', '"q" \'x\'.bin', '.env', '☂ ä.md'];
      mkdirSync(join(base, 'trip/day 1/late'), { recursive: true });
      mkdirSync(join(base, 'trip/empty'));
      names.forEach((name) => writeFileSync(join(base, 'trip/day 1/late', name), `is ${name}`));
      writeFileSync(join(base, 'trip/top.txt'), 'top');
      writeFileSync(join(base, 'secret.txt'), 'secret');
      symlinkSync(join(base, 'secret.txt'), join(base, 'trip/link.txt'));
      symlinkSync(base, join(base, 'trip/out'));
      const wanted = ['/home/mercy/trip/top.txt', ...names.map((name) => `/home/mercy/trip/day 1/late/${name}`)].sort();
      const door = new Door();
      const now = await open(dist, door);
      const cdp = await now.page.context().newCDPSession(now.page);
      const box = await now.page.getByRole('list', { name: /^Files in/ }).first().boundingBox();
      const data = { items: [], files: [join(base, 'trip')], dragOperationsMask: 1 };
      for (const type of ['dragEnter', 'dragOver', 'drop']) await cdp.send('Input.dispatchDragEvent', { type, x: box.x + 20, y: box.y + box.height - 10, data });
      await now.page.getByText(/files are on mercy\.$/).waitFor({ timeout: 15_000 });
      const got = [...door.files.keys()].sort();
      const good = wanted.every((path) => door.files.get(path)?.equals(readFileSync(join(base, path.slice(12)))));
      const secret = [...door.files.values()].some((one) => one.toString() === 'secret');
      say(good && door.folders.includes('/home/mercy/trip/empty'), 'a dropped folder arrives with its structure and its names', `${got.length} files, ${door.folders.length} folders`);
      say(!secret, 'what a link in it leads to stays out', got.filter((path) => !wanted.includes(path)).join(', ') || 'nothing more than its own files came');
      await now.close();
      const again = new Door();
      const chosen = await open(dist, again);
      await choose(chosen.page, 'A folder to send', join(base, 'trip'));
      await chosen.page.getByText(/files are on mercy\.$/).waitFor({ timeout: 15_000 });
      say(wanted.every((path) => again.files.has(path)), 'the same folder, chosen in the browser\'s own window', `${again.files.size} files, ${again.folders.length} folders`);
      await chosen.close();
    } finally { rmSync(base, { recursive: true, force: true }); }
  }

  /** The real database of the browser: files from another app with a target go on after the app was closed. */
  async function shared(dist) {
    const door = new Door();
    const now = await open(dist, door);
    await now.page.evaluate(async () => {
      const db = await new Promise((done) => { const ask = indexedDB.open('vpc-share', 1); ask.onupgradeneeded = () => ask.result.createObjectStore('files', { keyPath: 'id' }); ask.onsuccess = () => done(ask.result); });
      const action = db.transaction('files', 'readwrite');
      for (const [id, to] of [['1', { pc: 'mercy', dir: { path: '/home/mercy/Downloads' } }], ['2', undefined]]) action.objectStore('files').put({ id, at: 1, name: `photo ${id}.jpg`, type: 'image/jpeg', file: new File([`photo ${id}`], `photo ${id}.jpg`), to });
      await new Promise((done) => { action.oncomplete = done; });
      db.close();
    });
    await now.page.reload();
    await now.page.getByText('photo 1.jpg is on mercy.').waitFor({ timeout: 15_000 });
    const left = await now.page.evaluate(() => new Promise((done) => { const ask = indexedDB.open('vpc-share', 1); ask.onsuccess = () => { const all = ask.result.transaction('files').objectStore('files').getAll(); all.onsuccess = () => done(all.result.map(({ id }) => id)); }; }));
    say(door.files.size === 1 && door.files.get('/home/mercy/Downloads/photo 1.jpg')?.toString() === 'photo 1' && left.join() === '2', 'a shared file with a target goes on after a reload, one without waits', `${[...door.files.keys()].join(', ') || 'nothing'} sent, ${left.length} kept`);
    await now.close();
  }

  /** The page holds on while files are on their way. A download is no leaving of it, whichever PC it comes from. */
  async function download(dist) {
    for (const pc of ['mercy', 'girni']) {
      const set = show('both');
      const { pcs } = set;
      const door = new Door();
      Object.assign(pcs.mercy.acts, door.acts);
      pcs[pc].acts['files.download'] = () => ({ url: '/dl/T', name: 'report.pdf', id: 'd' });
      const now = await stage({ ...set, pcs, door: 'web', size: 'desk', dist });
      await now.page.route('**/up/**', () => new Promise(() => {}));
      await now.page.context().route('**/dl/**', (route) => route.fulfill({ headers: { 'Content-Disposition': 'attachment; filename="report.pdf"', 'Content-Type': 'application/octet-stream' }, body: 'whole' }));
      await now.page.getByRole('list', { name: /^Files in/ }).nth(1).waitFor();
      const nth = pc === 'mercy' ? 0 : 1;                                      // the halves stand in the order of the PCs
      await now.page.getByRole('button', { name: 'Add files or a folder' }).first().click();
      await now.page.getByLabel('Files to send', { exact: true }).setInputFiles({ name: 'a.bin', mimeType: 'x/y', buffer: bytes(1000) });
      await now.page.getByRole('region', { name: 'Transfers' }).waitFor();
      const asked = [];
      now.page.on('dialog', (dialog) => { asked.push(dialog.type()); void dialog.dismiss(); });
      await now.page.getByRole('checkbox', { name: 'Select report.pdf' }).nth(nth).click();
      const came = now.page.waitForEvent('download', { timeout: 6000 }).then((file) => file.suggestedFilename(), () => 'nothing came');
      await now.page.getByRole('toolbar').getByRole('button', { name: 'Download', exact: true }).click();
      const got = await came;
      say(got === 'report.pdf' && !asked.length,`a download from ${pc} while a file is on its way`, asked.length ? `the page asked: ${asked}` : got);
      await now.page.waitForTimeout(700);                                     // lib/leaving.ts keeps quiet for half a second
      await now.page.close({ runBeforeUnload: true });
      await new Promise((done) => { setTimeout(done, 500); });
      say(asked.includes('beforeunload'), '   and closing the page still asks');
      await now.close();
    }
  }

  /** Twenty films of 300 MB: files with holes, so that they take no room on this disk. The door takes them as good as whole; counting them is the work. */
  async function many(dist) {
    const base = temp();
    try {
      const films = Array.from({ length: 20 }, (_, i) => { const path = join(base, `film ${i}.mp4`); writeFileSync(path, ''); truncateSync(path, 300 * MB); return path; });
      const door = new Door();
      const offer = door.acts['files.upload'];
      door.acts['files.upload'] = (args) => ({ ...offer(args), offset: args.size });
      const now = await open(dist, door);
      await now.page.unroute('**/up/**');
      let checks = 0;
      await now.page.route('**/up/**', (route) => { checks += route.request().method() === 'PUT' ? 1 : 0; return route.fulfill({ headers: cors, json: new URL(route.request().url()).searchParams.get('sum') === 'later' ? { offset: 300 * MB } : { saved: '/x' } }); });
      const system = await now.page.context().browser().newBrowserCDPSession();
      const memory = async () => {
        const { processInfo } = await system.send('SystemInfo.getProcessInfo');
        return Math.max(...processInfo.filter(({ type }) => type === 'renderer').map(({ id }) => { try { return Number(/RssAnon:\s+(\d+)/.exec(readFileSync(`/proc/${id}/status`, 'utf8'))[1]) / 1024; } catch { return 0; } }));
      };
      const before = await memory();
      const cdp = await now.page.context().newCDPSession(now.page);
      await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
      await choose(now.page, 'Files to send', films);
      await now.page.evaluate(() => { const took = window.took = []; let last = performance.now(); const next = () => { const at = performance.now(); took.push(at - last); last = at; requestAnimationFrame(next); }; requestAnimationFrame(next); });
      let most = 0;
      const end = Date.now() + 120_000;
      const over = now.page.getByText('20 files are on mercy.').waitFor({ timeout: 120_000 }).then(() => true, () => true);
      for (let done = false; !done && Date.now() < end;) { most = Math.max(most, await memory()); done = await Promise.race([over, new Promise((go) => { setTimeout(() => go(false), 100); })]); }
      const frames = (await now.page.evaluate(() => window.took)).sort((a, b) => a - b);
      const at = (part) => frames[Math.floor(frames.length * part)];
      say(checks === 20 && most - before < 200, 'twenty films of 300 MB do not fill the memory', `at most ${Math.round(most - before)} MB more than before, ${checks} compared`);
      say(at(0.5) < 34 && at(0.95) < 100, 'and the page stays smooth on a processor that is 4 times slower', `median ${at(0.5).toFixed(1)} ms a frame, 95 of 100 below ${at(0.95).toFixed(1)} ms, longest ${frames.at(-1).toFixed(0)} ms`);
      await now.close();
    } finally { rmSync(base, { recursive: true, force: true }); }
  }

  /** A folder with 3,000 small files, and the PC locks itself while the first of them are on their way. */
  async function crowd(dist) {
    const base = temp();
    try {
      mkdirSync(join(base, 'trip'));
      for (let i = 0; i < 3000; i += 1) writeFileSync(join(base, 'trip', `f${String(i).padStart(4, '0')}.txt`), `file ${i}`);
      const door = new Door();
      const now = await open(dist, door);
      let locked = false;
      const offer = door.acts['files.upload'];
      now.pcs.mercy.options.acts['files.upload'] = (args) => { if (door.asked.length === 3000 - 1 && !locked) { locked = true; setTimeout(() => now.pcs.mercy.lock('idle'), 50); } return offer(args); };
      const cdp = await now.page.context().newCDPSession(now.page);
      await choose(now.page, 'A folder to send', join(base, 'trip'));
      await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
      await now.page.evaluate(() => { const took = window.took = []; let last = performance.now(); const next = () => { const at = performance.now(); took.push(at - last); last = at; requestAnimationFrame(next); }; requestAnimationFrame(next); });
      const began = Date.now();
      await now.page.getByText('3000 files are on mercy.').waitFor({ timeout: 240_000 });
      const frames = (await now.page.evaluate(() => window.took)).sort((a, b) => a - b);
      const good = [...door.files].every(([path, data]) => data.toString() === `file ${Number(/f(\d+)/.exec(path)[1])}`);
      say(locked && door.files.size === 3000 && good, '3,000 files go on after the PC has locked itself', `${Math.round((Date.now() - began) / 1000)} s`);
      say(frames[Math.floor(frames.length / 2)] < 34, 'and the page stays smooth on a processor that is 4 times slower', `median ${frames[Math.floor(frames.length / 2)].toFixed(1)} ms a frame, 95 of 100 below ${frames[Math.floor(frames.length * 0.95)].toFixed(1)} ms`);
      await now.close();
    } finally { rmSync(base, { recursive: true, force: true }); }
  }
  return [whole, folder, shared, download, many, crowd];
};
export default parts;
