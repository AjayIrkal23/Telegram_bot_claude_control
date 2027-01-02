// The layout and picture tools, against pages of a few lines in a real browser.   node --test scripts/*.test.mjs
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { homedir, tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { inWindows, web } from './built.mjs';
import { chrome } from './chrome.mjs';
import { endStages, stage } from './stage.mjs';

/** A "built app". */
const PAGE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<div id="root"><button style="width:80px;height:48px">Open</button></div>`;

let dist;
let browser;

before(async () => {
  dist = mkdtempSync(join(tmpdir(), 'vpc-tools-'));
  mkdirSync(join(dist, 'tg'));
  for (const file of ['index.html', 'tg/index.html']) writeFileSync(join(dist, file), PAGE);
  const { chromium } = await import('@playwright/test');
  browser = await chromium.launch(chrome);
});

after(async () => {
  await browser.close();
  await endStages();
  rmSync(dist, { recursive: true, force: true });
});

const PHONE = { width: 390, height: 844 };

/** `html` in a window of a phone, and what `look` says of it. */
async function inPage(html, look) {
  const context = await browser.newContext({ viewport: PHONE, hasTouch: true, isMobile: true });
  const page = await context.newPage();
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><body style="margin:0">${html}`);
  try { return await look(page); } finally { await context.close(); }
}

test('a text that may be shortened has to end with "…"', async () => {
  const { misfits } = await import('./misfits.mjs');
  const cut = (how) => `<p data-cut class="${how}" style="width:60px;overflow:hidden;white-space:nowrap;text-overflow:${how}">A name that does not fit</p>`;
  const found = await inPage(cut('clip') + cut('ellipsis'), (page) => page.evaluate(misfits, false));
  assert.equal(found.filter((what) => what.includes('without "…"')).length, 1);
  assert.match(found.join('\n'), /^p\.clip .*is cut off without "…"$/m);
});

test('a danger button and a yes stand 8 px from whatever is beside them', async () => {
  const { misfits } = await import('./misfits.mjs');
  const row = (first, gap) => `<div style="display:flex;gap:${gap}px;margin:20px">
    <button style="width:100px;height:44px" ${first}>Cancel</button></div>`.replace('</div>', '<button style="width:100px;height:44px">Keep</button></div>');
  const found = await inPage(row('data-kind="danger"', 2) + row('data-kind="danger"', 8) + row('data-kind="soft"', 2),
    (page) => page.evaluate(misfits, false));
  assert.deepEqual(found.filter((what) => what.includes('stands')), ['button "Cancel" stands 2 px from button "Keep"']);
  const yes = `<div style="display:flex;gap:4px"><button style="width:100px;height:44px"><span data-answer>Off</span></button>
    <button style="width:100px;height:44px">Cancel</button></div>`;
  assert.match((await inPage(yes, (page) => page.evaluate(misfits, false))).join('\n'), /button "Off" stands 4 px from button "Cancel"/);
  // A row that has scrolled under a bar is not its neighbour, nor is one that its own box has scrolled out of view.
  const button = (kind, name) => `<button data-kind="${kind}" style="width:100px;height:44px;margin:0">${name}</button>`;
  const under = `<nav style="position:fixed;top:0;left:0">${button('soft', 'Home')}</nav><main><div><div>${button('danger', 'Remove')}</div></div></main>`;
  const scrolled = `<div style="height:44px;overflow:hidden">${button('soft', 'Above')}<div>${button('danger', 'End')}</div></div>`;
  for (const html of [under, scrolled]) {
    const said = await inPage(html, (page) => page.evaluate(misfits, false));
    assert.deepEqual(said.filter((what) => what.includes('stands')), []);
  }
});

test('contrast is read from what is painted: on a picture, on glass, and below the fold', async () => {
  const { contrast } = await import('./contrast.mjs');
  const on = (ground, color, text) => `<div style="background:linear-gradient(${ground},${ground});padding:20px"><span style="color:${color}">${text}</span></div>`;
  const glass = `<div style="background:linear-gradient(#000,#000)"><div style="background:rgba(255,255,255,.1);backdrop-filter:blur(4px);padding:20px">
    <span style="color:#444">on glass</span></div></div>`;
  const caret = on('#fff', '#222', 'caret<i class="cm-cursorLayer" style="position:absolute;left:20px;width:12px;height:24px;background:#222"></i>');   // the editor's cursor is no ground of a word
  const html = on('#222', '#444', 'dim on dark') + on('#fff', '#222', 'clear on light') + caret + glass + '<div style="height:1500px"></div>' + on('#000', '#222', 'far below');
  const [found, size] = await inPage(html, async (page) => [await contrast(page), page.viewportSize()]), listed = found.join('\n');
  for (const text of ['dim on dark', 'on glass', 'far below']) assert.match(listed, new RegExp(`"${text}": [0-9.]+:1, needs 4.5`));
  assert.doesNotMatch(listed, /clear on light|caret/);
  assert.deepEqual(size, PHONE);
});

test('a field is read where its letters stand, and nothing is judged through what lies over it', async () => {
  const { contrast } = await import('./contrast.mjs');
  const field = (value, color, ground) =>
    `<input value="${value}" style="display:block;margin:20px;padding:10px;color:${color};background:${ground};border:2px solid #222">`;
  const covered = `<div style="background:#000;height:40px"><span style="color:#fff">half under a bar</span></div>
    <div style="position:fixed;top:12px;left:0;right:0;height:40px;background:#fff"></div><div style="height:40px"></div>`;
  // A short message lets a finger through, and still lies over what is under it.
  const message = `<p style="position:fixed;bottom:20px;margin:0;color:#000">under it</p><div popover="manual" style="inset:auto 0 0;margin:0;border:0;padding:20px;width:auto;pointer-events:none;background:none">
    <div style="background:#000;padding:20px"><span style="color:#333">weak in the message</span></div></div>`;
  const found = await inPage(covered + field('clear', '#222', '#fff') + field('faint', '#444', '#222') + message,
    async (page) => { await page.evaluate(() => document.querySelector('[popover]').showPopover()); return contrast(page); });
  assert.deepEqual(found.map((what) => what.split(':')[0]), ['input "faint"', 'span "weak in the message"']);
});

test('all faults of contrast are named, also in a box that scrolls and far below, and none that the row above a label makes', async () => {
  const { contrast } = await import('./contrast.mjs');
  const dim = (text) => `<p style="color:#ccc;margin:2px">${text}</p>`;
  const many = Array.from({ length: 20 }, (_, i) => dim(`dim ${i}`)).join('');
  const box = `<div id="box" style="height:200px;overflow:auto"><div style="height:600px"></div>${dim('in a box')}</div>`;
  const [found, stands] = await inPage(`${many}${box}<div style="height:5000px"></div>${dim('far below')}`, async (page) => {
    await page.evaluate(() => { document.querySelector('#box').scrollTop = 90; });
    return [await contrast(page), await page.evaluate(() => document.querySelector('#box').scrollTop)];
  });
  assert.equal(found.length, 22, found.join('\n'));
  assert.equal(stands, 90);
  const label = '<div style="background:#000;height:20.5px"></div><div style="background:#fff;font-size:12px;line-height:12px"><span style="color:#000">Go</span></div>';
  assert.deepEqual(await inPage(label, contrast), []);
});

test('a socket that no script fakes does not go out, and the route of a scene still comes first', async (t) => {
  let reached = 0;
  const host = createServer((socket) => { reached += 1; socket.destroy(); });
  await new Promise((done) => host.listen(0, '127.0.0.1', done));
  const now = await stage({ dist });
  t.after(() => now.close().finally(() => host.close()));      // a server left open would hold a failed run for ever
  await now.page.goto(`${new URL(now.page.url()).origin}/healthz`);          // a page without the policy of the app
  await now.page.routeWebSocket(/\/ws\/screen$/, (socket) => socket.send('x'));
  const said = await now.page.evaluate((at) => Promise.all(['term', 'screen'].map((way) => new Promise((done) => {
    const socket = new WebSocket(`${at}/ws/${way}`);
    [socket.onmessage, socket.onclose] = [() => done('answered'), () => done('ended')];
  }))), `ws://127.0.0.1:${host.address().port}`);
  assert.deepEqual([...said, reached], ['ended', 'answered', 0]);
});

test('the fake door sends the headers of the real one, and has no more files than it', async () => {
  writeFileSync(join(dist, 'notes.json'), '{}');
  const now = await stage({ dist, door: 'tg' });
  const [framed, opener, script, stranger] = await now.page.evaluate(async () => [
    (await fetch('/tg/')).headers.get('content-security-policy'), (await fetch('/')).headers.get('cross-origin-opener-policy'),
    (await fetch('/icons/a.svg')).headers.get('content-security-policy'), (await fetch('/notes.json')).status,
  ]);
  await now.close();
  assert.match(framed, /frame-ancestors https:\/\/web\.telegram\.org https:\/\/webk\.telegram\.org https:\/\/weba\.telegram\.org$/);
  assert.equal(opener, 'same-origin');
  assert.equal(script, null);
  assert.equal(stranger, 404);
});

test('a wrong name of a PC in a scene is no picture of the usual state', async () => {
  await assert.rejects(stage({ dist, pcs: { merci: { online: false } } }), /there is no PC "merci"/);
  await assert.rejects(stage({ dist, path: ['merci', 'files'] }), /there is no PC "merci"/);
});

test('a run that looked at nothing does not pass', () => {
  const env = { ...process.env, VPC_DIST: dist, VPC_ONLY: 'no-such-scene' };
  const fit = spawnSync(process.execPath, ['scripts/fit.mjs'], { cwd: web, env, encoding: 'utf8', timeout: 120_000 });
  assert.equal(fit.status, 2, fit.stdout + fit.stderr);
  const pictures = ['scripts/look.mjs', 'none', 'scripts/scenes.mjs', join(dist, 'pictures'), 'no-such-scene'];
  const look = spawnSync(process.execPath, pictures, { cwd: web, env, encoding: 'utf8', timeout: 120_000 });
  assert.equal(look.status, 2, look.stdout + look.stderr);
});

const SKILL = join(homedir(), '.claude/skills/ui-floor-check/scripts/measure.js');

test('a field that has the cursor already is not said to show no focus', { skip: !existsSync(SKILL) }, () => {
  const scenes = join(dist, 'focused.mjs');
  writeFileSync(scenes, `export const scenes = [{ name: 'focused', set: { size: { width: 390, height: 844 }, theme: 'light' },
    do: ({ page }) => page.evaluate(() => { document.body.innerHTML = '<input>'; document.querySelector('input').focus(); }) }];`);
  const env = { ...process.env, VPC_DIST: dist };
  const run = spawnSync(process.execPath, ['scripts/look.mjs', 'none', scenes, join(dist, 'pictures')], { cwd: web, env, encoding: 'utf8', timeout: 120_000 });
  assert.match(run.stdout, /focused-390-light/, run.stderr);
  assert.doesNotMatch(run.stdout, /focus:/);
});

/** `look.mjs` with these scenes, on the page of this test. */
function look(scenes, areas = 'none') {
  const file = join(dist, 'given.mjs');
  writeFileSync(file, `export const scenes = [${scenes.join(', ')}];`);
  return spawnSync(process.execPath, ['scripts/look.mjs', areas, file, join(dist, 'pictures')], { cwd: web, env: { ...process.env, VPC_DIST: dist }, encoding: 'utf8', timeout: 120_000 });
}
const one = (name, more = '') => `{ name: '${name}', set: { size: 'phone', theme: 'light'${more} } }`;

test('a scene that cannot be opened does not stop the others, and the last line counts', () => {
  const run = look([one('strange', ', pcs: { merci: {} }'), one('usual')]);
  assert.match(run.stdout, /^!! strange-phone-light\n +FAILED .*there is no PC "merci"/m, run.stderr);
  assert.match(run.stdout, /^(ok|!!) usual-phone-light/m);
  assert.match(run.stdout, /^2 pictures: 1 failed, 0 with too little contrast/m);
  assert.equal(run.status, 1);
});

test('a text that nobody can read ends the run with an error', () => {
  const run = look([`{ ...${one('dim')}, do: ({ page }) => page.evaluate(() => { document.body.innerHTML = '<p style="color:#ccc">dim</p>'; }) }`]);
  assert.match(run.stdout, /contrast \(1\): \["p \\"dim\\": 1\.6/, run.stderr);
  assert.equal(run.status, 1);
});

test('an area that is not there is no picture of another page', () => {
  const run = look([one('usual')], 'filez');
  assert.match(run.stderr, /there is no src\/areas\/filez\/index\.tsx/);
  assert.equal(run.status, 2);
});

test('a drag edge counts as wide as its ::before or ::after makes it, a bare line as the line, also behind an open sheet', { skip: !existsSync(SKILL) }, () => {
  const edge = (name, x) => `<div role="separator" tabindex="0" aria-label="${name}" class="${name}" style="position:absolute;top:0;left:${x}px;width:1px;height:400px"></div>`;
  const page = `<style>.held::after,.heldBefore::before{content:'';position:absolute;inset:0 -12px}</style>${edge('held', 100)}${edge('heldBefore', 180)}${edge('bare', 250)}<dialog></dialog>`;
  const run = look([['edges', ''], ['covered', 'document.querySelector("dialog").showModal();']].map(([name, then]) => `{ ...${one(name)}, do: ({ page }) => page.evaluate((html) => { document.body.innerHTML = html; ${then} }, ${JSON.stringify(page)}) }`));
  for (const name of ['edges', 'covered']) assert.match(run.stdout, new RegExp(`!! ${name}-[^\\n]*\\n(?: {3}[^\\n]*\\n)*? {3}targets [^\\n]*bare`), run.stderr);
  assert.doesNotMatch(run.stdout, /targets .*held/);
});

test('an empty VPC_AT_ONCE still does the work', async () => {
  const before_ = process.env.VPC_AT_ONCE;
  process.env.VPC_AT_ONCE = '';
  const done = [];
  await inWindows([1, 2, 3], async (n) => { done.push(n); });
  if (before_ === undefined) delete process.env.VPC_AT_ONCE; else process.env.VPC_AT_ONCE = before_;
  assert.deepEqual(done.sort(), [1, 2, 3]);
});

/** A run of its own around `work`, and whether its build folder is still there afterwards. `more` stands over the environment. */
function alone(work, more = {}) {
  const script = `import { withBuild } from './scripts/built.mjs'; import { stage } from './scripts/stage.mjs';
    await withBuild([], async (dist) => { process.stdout.write(dist + '\\n'); ${work} });`;
  const env = { ...process.env, ...more };
  if (!more.VPC_DIST) delete env.VPC_DIST;
  const run = spawnSync(process.execPath, ['--input-type=module', '-e', script], { cwd: web, env, encoding: 'utf8', timeout: 180_000 });
  const folder = run.stdout.trim().split('\n')[0];
  const left = existsSync(folder);
  if (folder.includes('vpc-look-')) rmSync(folder, { recursive: true, force: true });
  return { ...run, folder, left };
}
const WAIT = 'await new Promise((done) => setTimeout(done, 20000));';

test('a build has its texts filled in, and its folder goes away when the run is ended from outside', () => {
  const run = alone(`const { readFileSync } = await import('node:fs'); console.log(readFileSync(dist + '/index.html', 'utf8').match(/%[A-Z]+%/g));
    process.kill(process.pid, 'SIGTERM'); ${WAIT}`);
  assert.match(run.folder, /vpc-look-/, run.stderr);
  assert.match(run.stdout, /\nnull\n/);
  assert.equal(run.left, false);
});

test('a build folder goes away when no browser can be started', () => {
  const run = alone('await stage({ dist });', { HOME: join(dist, 'nobody'), PLAYWRIGHT_BROWSERS_PATH: join(dist, 'nobody') });
  assert.match(run.folder, /vpc-look-/, run.stderr);
  if (run.status === 0) return;                 // Google Chrome is installed for the whole PC: it was found without a home
  assert.equal(run.left, false);
});

test('a run ends when it is told to, also with a browser open and a folder that was built before', () => {
  const at = Date.now();
  const run = alone(`await stage({ dist }); process.kill(process.pid, 'SIGTERM'); ${WAIT} console.log('went on');`, { VPC_DIST: dist });
  assert.equal(run.status, 1, run.stderr);
  assert.doesNotMatch(run.stdout, /went on/);
  assert.ok(Date.now() - at < 20_000);
  assert.equal(run.left, true);                 // it is not ours to take away
});
