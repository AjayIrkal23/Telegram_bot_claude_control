import { expect, test } from 'vitest';
// @ts-expect-error a script of the build, without types
import { addresses, manifestFor, offlineLook, pcs, SHOTS } from '../../../scripts/manifests.mjs';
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
  for (const page of [browserPage, telegramPage]) expect(page.match(/%PAGES%/g)).toHaveLength(1);
  for (const place of ['%WHY%', '%PC%', '%OTHERS%', '%LIGHT%', '%DARK%']) expect(offline).toContain(place);
  expect(offline).not.toMatch(/<script|javascript:|\son\w+=/i);
  expect(browserPage.match(/<script/g)).toHaveLength(1);
  expect(browserPage).not.toMatch(/<script(?![^>]*\ssrc=)/);
  expect(telegramPage).not.toMatch(/<script(?![^>]*\ssrc=)/);
  expect(addresses).toBe('mercy: <a href="https://pc.docketrun.in/">pc.docketrun.in</a> · girni: <a href="https://pc-girni.docketrun.in/">pc-girni.docketrun.in</a>');
});

test('the offline page wears the colours of the app, and the build stops when one is missing', () => {
  const [light, dark] = offlineLook(tokens);
  for (const name of ['page', 'text', 'hint', 'soft', 'corner']) expect(light).toMatch(new RegExp(`--${name}: [^;]+;`));
  for (const name of ['page', 'text', 'hint']) expect(dark).toContain(`--${name}: `);
  expect(light).not.toBe(dark);
  expect(() => offlineLook(tokens.replaceAll('--hint:', '--other:'))).toThrow('--hint');
});
