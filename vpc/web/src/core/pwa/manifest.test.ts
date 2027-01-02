import { execFileSync } from 'node:child_process';
import { expect, test } from 'vitest';
// @ts-expect-error a script of the build, without types
import { GROUNDS, launchPictures, withLaunchPictures } from '../../../scripts/launch.mjs';
// @ts-expect-error a script of the build, without types
import { manifestFor, offlineLook, pcs, SHOTS } from '../../../scripts/manifests.mjs';
import browserPage from '../../../index.html?raw';
import telegramPage from '../../../tg/index.html?raw';
import offline from '../../../public/offline.html?raw';
import tokens from '../../styles/tokens.css?raw';

const [mercy, girni] = pcs;
/** Width and height as a PNG file says them. */
const sizes = Object.fromEntries(Object.entries(import.meta.glob('../../../public/icons/**/*.png', { query: '?inline', import: 'default', eager: true })).map(([path, data]) => {
  const bytes = Uint8Array.from(atob(String(data).split(',')[1]), (char) => char.charCodeAt(0));
  const view = new DataView(bytes.buffer);
  return [path.replace('../../../public', ''), `${view.getUint32(16)}x${view.getUint32(20)}`];
}));

test('one manifest for each PC of the list: the first serves all, every other itself', () => {
  expect(pcs.map((pc: object) => manifestFor(pc)).map(({ id, name, short_name, start_url, scope, display }: Record<string, string>) => [id, name, short_name, start_url, scope, display])).toEqual([
    ['/', 'Docketrun Assist', 'Assist', '/', '/', 'standalone'], ['/', 'Docketrun Assist girni', 'Assist girni', '/', '/', 'standalone'],
  ]);
  const cuts = (pc: object) => manifestFor(pc).shortcuts.map(({ name, short_name, url }: Record<string, string>) => [name, short_name, url]);
  expect(cuts(mercy)).toEqual([
    ['Screen of mercy', 'Screen', '/?pc=mercy&view=screen'], ['Terminal of mercy', 'Terminal', '/?pc=mercy&view=terminal'],
    ['girni', undefined, '/?pc=girni'], ['mercy', undefined, '/?pc=mercy'],
  ]);
  expect(cuts(girni)).toEqual([
    ['Screen of girni', 'Screen', '/?pc=girni&view=screen'], ['Terminal of girni', 'Terminal', '/?pc=girni&view=terminal'], ['girni', undefined, '/?pc=girni'],
  ]);
  expect(manifestFor(mercy).share_target).toEqual({
    action: '/share', method: 'POST', enctype: 'multipart/form-data',
    params: { title: 'title', text: 'text', url: 'url', files: [{ name: 'files', accept: ['*/*'] }] },
  });
});

test('a PC with Windows has no "Terminal"', () => {
  const [, second] = manifestFor({ ...mercy, system: 'windows' }).shortcuts;
  expect([second.name, second.short_name]).toEqual(['PowerShell of mercy', 'PowerShell']);
});

test('any number of PCs, any names: all on the first page, each on its own, no screen without a desktop', () => {
  const list = [{ name: 'studio', system: 'linux' }, { name: 'lab', system: 'linux', desktop: false }, { name: 'office' }, { name: 'attic' }];
  const names = (pc: object) => manifestFor(pc, [], list).shortcuts.map(({ name }: { name: string }) => name);
  expect(names(list[0])).toEqual(['Screen of studio', 'Terminal of studio', 'lab', 'office', 'attic', 'studio']);
  expect(names(list[1])).toEqual(['Terminal of lab', 'lab']);
  // Nobody drew a picture of these.
  expect(manifestFor(list[0], [], list).shortcuts.at(-1).icons[0].src).toBe('/icons/icon-192.png');
});

/** What manifests.mjs adds to a built folder, without and with `--manifests`. */
const BUILT = `
const { cpSync, mkdtempSync, mkdirSync, readdirSync, rmSync, writeFileSync } = require('node:fs');
const added = (more) => {
  const dist = mkdtempSync(require('node:os').tmpdir() + '/dist-');
  cpSync('public', dist, { recursive: true });
  mkdirSync(dist + '/tg');
  writeFileSync(dist + '/index.html', '<head></head>');
  const before = new Set(readdirSync(dist));
  require('node:child_process').execFileSync(process.execPath, ['scripts/manifests.mjs', dist, ...more], { stdio: 'ignore' });
  const found = readdirSync(dist).filter((name) => !before.has(name)).sort();
  rmSync(dist, { recursive: true });
  return found;
};
console.log(JSON.stringify([added([]), added(['--manifests'])]));`;

test('a release gets no manifest and no config.json: each PC writes its own', () => {
  expect(JSON.parse(execFileSync('node', ['-e', BUILT], { encoding: 'utf8' }))).toEqual([[], ['manifest.webmanifest', 'manifests']]);
});

test('every picture that a manifest names is there in the size that it says', () => {
  for (const pc of pcs) {
    const there = SHOTS.map(({ name }: { name: string }) => name).filter((name: string) => sizes[`/icons/shots/${name}.png`]);
    const { icons, shortcuts, screenshots } = manifestFor(pc, there);
    for (const { src, sizes: said } of [...icons, ...shortcuts.flatMap((one: { icons: object[] }) => one.icons), ...screenshots]) expect([src, sizes[src]]).toEqual([src, said]);
  }
  expect(sizes['/icons/badge-96.png']).toBe('96x96');
  expect(sizes['/icons/shots/phone-home.png']).toBeTruthy();
});

test('the pages that show when nothing else does have their places, and no script', () => {
  // The same file on every PC: it names no address of one (contracts 27.1).
  for (const page of [browserPage, telegramPage]) {
    expect(page).toContain('Open the address of another of your PCs.');
    expect(page).not.toMatch(/%PAGES%|docketrun\.in/);
  }
  for (const place of ['%WHY%', '%PC%', '%OTHERS%', '%LIGHT%', '%DARK%']) expect(offline).toContain(place);
  expect(offline).not.toMatch(/<script|javascript:|\son\w+=/i);
  expect(browserPage.match(/<script/g)).toHaveLength(1);
  expect(browserPage).not.toMatch(/<script(?![^>]*\ssrc=)/);
  expect(telegramPage).not.toMatch(/<script(?![^>]*\ssrc=)/);
});

type Picture = { file: string; width: number; height: number; media: string };

test('an iPhone or iPad finds one launch picture for its screen, there in the size the line says', () => {
  const all: Picture[] = launchPictures();
  for (const { file, width, height } of all) expect([file, sizes[`/icons/${file}`]]).toEqual([file, `${width}x${height}`]);
  expect(new Set(all.map(({ media }) => media)).size).toBe(all.length);
  // An iPhone 16 by night, and an 11" iPad that lies down: Apple keeps the upright device-width there.
  const found = (media: string) => all.find((one) => one.media === media)?.file;
  expect(found('(prefers-color-scheme: dark) and (device-width: 393px) and (device-height: 852px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)'))
    .toBe('launch/1179x2556-dark.png');
  expect(found('(prefers-color-scheme: light) and (device-width: 820px) and (device-height: 1180px) and (-webkit-device-pixel-ratio: 2) and (orientation: landscape)'))
    .toBe('launch/2360x1640-light.png');
});

test('the browser\'s page names every launch picture in its head, on the ground of the app', () => {
  const page = withLaunchPictures(browserPage);
  const head = page.slice(0, page.indexOf('</head>'));
  expect([...head.matchAll(/<link rel="apple-touch-startup-image" media="[^"]+" href="\/icons\/(launch\/[^"]+)" \/>/g)].map((line) => line[1]))
    .toEqual(launchPictures().map(({ file }: Picture) => file));
  expect(() => withLaunchPictures('<p>no head</p>')).toThrow('no </head>');
  const [light, dark] = offlineLook(tokens);
  expect([light, dark].map((look) => /--page: ([^;]+);/.exec(look)![1])).toEqual([GROUNDS.light, GROUNDS.dark]);
});

/** compress.mjs on a folder of its own; what lies in it afterwards. */
const COMPRESS = `
const { mkdtempSync, readdirSync, rmSync, writeFileSync } = require('node:fs');
const dist = mkdtempSync(require('node:os').tmpdir() + '/dist-');
for (const name of ['app.js', 'manifest.webmanifest']) writeFileSync(dist + '/' + name, 'x'.repeat(4096));
require('node:child_process').execFileSync(process.execPath, ['scripts/compress.mjs', dist]);
console.log(JSON.stringify(readdirSync(dist).sort()));
rmSync(dist, { recursive: true });`;

test('no packed manifest is built: the installer puts that of its own PC under the plain name', () => {
  expect(JSON.parse(execFileSync('node', ['-e', COMPRESS], { encoding: 'utf8' }))).toEqual(['app.js', 'app.js.br', 'app.js.gz', 'manifest.webmanifest']);
});

test('the pictures of the install sheet are named as the contract names them', () => {
  expect(manifestFor(mercy).screenshots.map(({ label }: { label: string }) => label)).toEqual(['Both PCs', 'A terminal', 'On a computer']);
});

test('the offline page wears the colours of the app, and the build stops when one is missing', () => {
  const [light, dark] = offlineLook(tokens);
  for (const name of ['page', 'text', 'hint', 'soft', 'corner']) expect(light).toMatch(new RegExp(`--${name}: [^;]+;`));
  for (const name of ['page', 'text', 'hint']) expect(dark).toContain(`--${name}: `);
  expect(light).not.toBe(dark);
  expect(() => offlineLook(tokens.replaceAll('--hint:', '--other:'))).toThrow('--hint');
});
