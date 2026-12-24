import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { currentPath, replace } from '../state/nav.ts';
import { keepPicture } from '../state/picture.ts';
import { renderApp } from '../testing.tsx';
import { live } from '../testing/fixtures.ts';
import type { ClaudeSession, Term } from '../types/home.ts';
import { courseOf, courseText, noteCpu, ROOM } from './course.ts';
import { needsOf, terminalsOf } from './needs.ts';

const GB = 1024 ** 3;
const NOW = 1_900_000_000;
const click = (name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
const term = (over: Partial<Term>): Term => ({ id: 't1', title: 'build', root: false, folder: '/home/mercy/assist', command: 'zsh', created: NOW - 240, dead: false, ...over });

let made = 0;
beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(new Blob(['x'])));
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => `blob:${made += 1}`, revokeObjectURL: vi.fn() }));
});
afterEach(() => { replace([]); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test('what costs something stands first, and says how much is left', () => {
  const found = needsOf('girni', {
    slow: { disks: [{ mount: '/', total: 460 * GB, used: 451 * GB }, { mount: '/data', total: 900 * GB, used: 100 * GB }], temps: [{ label: 'CPU', c: 95 }] },
    updates: { apt: [{ security: true }, { security: false }], snap: [{}], firmware: [] }, reboot: ['dbus'], failed: 1, guard: 'unlocked',
  });
  expect(found.map(({ text, note, warn }) => [text, note, warn])).toEqual([
    ['Disk almost full', 'girni, 9 GB left', true], ['95 °C', 'girni, CPU', true], ['1 failed service', 'girni', true],
    ['A restart is due', 'girni', false], ['3 updates', 'girni, 1 for security', false],
  ]);
  expect(found[4].path).toEqual(['girni', 'settings', 'updates']);
  expect(needsOf('girni', {})).toEqual([]);
});

test('a disk is as full as `df` says: what only root may fill does not count as free', () => {
  expect(needsOf('mercy', { slow: { disks: [{ mount: '/x', total: 100 * GB, used: 88 * GB, avail: 6 * GB }], temps: [] } })).toMatchObject([{ note: 'mercy, /x, 6 GB left' }]);
});

test('a terminal says how long something runs in it, and a shell that waits is idle', () => {
  const claude: ClaudeSession[] = [{ key: 'ab', label: 'face_detect', folder: '/home/mercy/x', dead: false }, { key: 'cd', label: 'old', folder: '/', dead: true }];
  const rows = [term({}), term({ id: 't2', command: 'node', created: NOW - 60 }), term({ id: 't3', dead: true, folder: '/var/log', root: true }), term({ id: 't4', command: 'pwsh.exe', folder: 'C:\\Users\\x\\code' })];
  expect(terminalsOf('mercy', rows, claude, NOW).map(({ id, folder, says }) => [id, folder, says])).toEqual([
    ['cab', '~/x', 'Claude'], ['t2', '~/assist', '1 min'], ['t1', '~/assist', 'idle'], ['t3', '/var/log', 'ended'], ['t4', '~\\code', 'idle'],
  ]);
});

test('the course holds ten minutes, one value for six seconds, and begins anew after a gap', () => {
  for (let s = 0; s < 660; s += 1) noteCpu('a', s < 330 ? 10 : 30, s * 1000);
  expect(courseOf('a')).toHaveLength(ROOM);
  expect(courseText(courseOf('a'))).toBe('last 10 minutes, highest 30 %');
  noteCpu('a', 5, 700_000);
  expect(courseOf('a')).toEqual([5]);
  expect(courseText([5])).toBe('highest 5 %');
});

test('Home puts the PCs side by side: the picture leads to the screen, a row to the thing that it names', async () => {
  const slow = { disks: [{ mount: '/', total: 100 * GB, used: 99 * GB }], temps: [] };
  renderApp([], { topics: { live: live(false), slow, terms: { rows: [term({ root: true })] } } });
  expect(screen.getAllByRole('button', { name: /^Screen of/ }).map((one) => one.getAttribute('aria-label'))).toEqual(['Screen of mercy', 'Screen of girni']);
  expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(3);
  await click('Disk almost fullmercy, 1 GB left');
  expect(currentPath()).toEqual(['mercy', 'overview', 'disks']);
  await act(async () => replace([]));
  await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: /^buildroot/ })[1]); });
  expect(currentPath()).toEqual(['girni', 'terminal', 't1']);
});

test('the last picture of a PC stands on Home only while that PC is unlocked, and is gone afterwards', async () => {
  const { links } = renderApp([]);
  const canvas = Object.assign(document.createElement('canvas'), { width: 1920, height: 1080 });
  const shown = () => [...document.querySelectorAll('img')].length;
  await act(async () => links.girni.set({ unlocked: false }));
  await act(async () => { await keepPicture('girni', canvas); });
  expect(shown()).toBe(0);
  await act(async () => { await keepPicture('mercy', canvas); });
  expect(shown()).toBe(1);
  await act(async () => links.mercy.set({ unlocked: false }));
  await waitFor(() => expect(shown()).toBe(0));
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1);
  await act(async () => links.mercy.set({ unlocked: true }));
  expect(shown()).toBe(0);
  // It locks while the picture is still being made.
  let made = () => {};
  vi.mocked(HTMLCanvasElement.prototype.toBlob).mockImplementationOnce((done) => { made = () => done(new Blob(['x'])); });
  const kept = keepPicture('mercy', canvas);
  await act(async () => { links.mercy.set({ unlocked: false }); made(); await kept; });
  expect(shown()).toBe(0);
});
