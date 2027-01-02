// The list of what there is to press and to see: every kind of registration under an id that no line number is part of, every file
// and every page in exactly one area, and nothing of the check in the build that ships.
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';
import { AREAS, WEB, check, inArea, list, registryPages, sources } from './list.mjs';
import { parse, rewrite } from './runtime/places.mjs';
import { scenesOf } from './states.mjs';

const SOURCE = `
export function Bar({ go }) {
  const hook = { onPointerDown: go, onDragOver };
  const map = [{ key: 'Mod-s', run: save }];
  socket.onmessage = read;
  window.addEventListener('keydown', press);
  window.removeEventListener('keydown', press);
  return <div onClick={go}><a href="/x">Help</a><summary>More</summary><button onClick={() => go(1)}>Save</button></div>;
}
`;

test('each registration has a place of file, component, element, property and count', () => {
  // A removeEventListener is wrapped like its partner and is no place of its own.
  const places = parse('src/Bar.ts', SOURCE.replace(/return .*;/, 'return null;')).sites.filter((site) => site.type !== 'unlisten').map((site) => site.place);
  assert.deepEqual(places.filter((place) => !place.includes('keymap')).sort(), [
    'src/Bar.ts#Bar/handlers.onDragOver[0]', 'src/Bar.ts#Bar/handlers.onPointerDown[0]', 'src/Bar.ts#Bar/socket.onmessage[0]', 'src/Bar.ts#Bar/window.on:keydown[0]',
  ]);
  assert.ok(places.includes('src/Bar.ts#Bar/keymap.Mod-s[0]'));
  const tsx = parse('src/Bar.tsx', SOURCE).sites.map((site) => site.place);
  for (const want of ['div.onClick[0]', 'a.href[0]', 'summary.summary[0]', 'button.onClick[0]']) assert.ok(tsx.includes(`src/Bar.tsx#Bar/${want}`), want);
  assert.deepEqual(parse('src/Bar.tsx', `\n\n\n${SOURCE}`).sites.map((site) => site.place), tsx, 'moved lines move no place');
});

test('what the transform wraps still adds and removes the same listener, and writes down that it ran', async () => {
  const work = mkdtempSync(join(tmpdir(), 'vpc-qa-list-'));
  const code = `export const target = new EventTarget(); export const calls = [];
const press = () => calls.push(1);
export function add() { target.addEventListener('x', press); }
export function remove() { target.removeEventListener('x', press); }`;
  const out = rewrite('src/a.ts', code, pathToFileURL(fileURLToPath(new URL('./runtime/marks.js', import.meta.url))).href);
  const file = join(work, 'a.mjs');
  writeFileSync(file, out.code);
  const module = await import(pathToFileURL(file));
  const { qa } = await import('./runtime/marks.js');
  module.add();
  const before = qa.ran.length;
  module.target.dispatchEvent(new Event('x'));
  assert.deepEqual(qa.ran.slice(before), ['src/a.ts#add/target.on:x[0]']);
  module.remove();
  module.target.dispatchEvent(new Event('x'));
  assert.equal(module.calls.length, 1);
  assert.equal(out.shift(1, 1), 1);
  rmSync(work, { recursive: true, force: true });
});

test('every file of src/ and every page of the registry is in exactly one area', () => {
  assert.deepEqual(check(sources(), registryPages()), []);
  assert.match(check(['src/nobody/x.ts'], [])[0], /in no area/);
  assert.match(check(['src/a.ts'], [], { one: ['src/*'], two: ['src/a.ts'] })[0], /in one and two/);
  assert.match(check([], ['wifi'], { one: [] })[0], /page wifi/);
  assert.equal(inArea('src/areas/files/transfers/Bar.tsx', AREAS.files), false);
  assert.equal(inArea('src/areas/files/transfers/Bar.tsx', AREAS.transfer), true);
  assert.equal(inArea('src/core/pages/Home.tsx', AREAS.core), false);
});

test('the list of overview has every on… of its files', () => {
  const found = list('overview');
  for (const file of sources().filter((one) => inArea(one, AREAS.overview) && one.endsWith('.tsx') && !one.includes('.test.'))) {
    const written = (readFileSync(join(WEB, file), 'utf8').match(/\son[A-Z]\w*=\{/g) ?? []).length;
    assert.equal(found.filter((item) => item.file === file && /\.on[A-Z]\w*\[/.test(item.place)).length, written, file);
  }
  assert.ok(found.some((item) => item.place === 'page:overview/cpu'));
  assert.ok(found.some((item) => item.place === 'state:overview:offline'));
  assert.throws(() => list('nowhere'), /no area/);
});

test('files and the transfer pages share one file of scenes, and each gets its own', async () => {
  const [files, transfer] = await Promise.all(['files', 'transfer'].map(async (area) => (await scenesOf(area)).map((scene) => scene.name)));
  assert.ok(transfer.includes('send') && files.includes('home'), 'both have scenes');
  assert.deepEqual(transfer.filter((name) => files.includes(name)), []);
});

test('the build that ships holds nothing of the check', { timeout: 120_000 }, async () => {
  const dist = mkdtempSync(join(tmpdir(), 'vpc-qa-shipped-'));
  await promisify(execFile)(join(WEB, 'node_modules/.bin/vite'), ['build', '--bypass-lock', '--outDir', dist, '--emptyOutDir', '--logLevel', 'warn'], { cwd: WEB });
  const scripts = readdirSync(dist, { recursive: true }).filter((file) => file.endsWith('.js'));
  assert.ok(scripts.length > 0);
  for (const file of scripts) assert.ok(!readFileSync(join(dist, file), 'utf8').includes('__qa'), file);
  rmSync(dist, { recursive: true, force: true });
});
