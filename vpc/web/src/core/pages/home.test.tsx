import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { currentPath, replace } from '../state/nav.ts';
import { keepPicture } from '../state/picture.ts';
import { renderApp, sayYes, typePin } from '../testing.tsx';
import { live } from '../testing/fixtures.ts';
import type { ClaudeSession, Facts, Term } from '../types/home.ts';
import { courseOf, courseText, noteCpu, ROOM, seedCpu } from './course.ts';
import { figuresOf } from './Figures.tsx';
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
  expect(needsOf('mercy', { slow: { disks: [{ mount: '/x', total: 100 * GB, used: 88 * GB, avail: 6 * GB }], temps: [] } })).toMatchObject([{ note: 'mercy, 6 GB left, /x' }]);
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

test('what the PC kept itself fills the course, as long as this page has not seen more', () => {
  const [start, own] = [6_000_000, Array.from({ length: 50 }, (_, i) => i)];
  noteCpu('b', 90, start);
  seedCpu('b', own, start + 1000);
  expect(courseOf('b')).toEqual(own);
  noteCpu('b', 7, start + 7000);
  expect(courseOf('b')).toEqual([...own, 7]);
  seedCpu('b', own, start + 8000);
  expect(courseOf('b')).toEqual([...own, 7]);             // shorter than what is here
  seedCpu('b', [1, 2], start + 100_000);
  expect(courseOf('b')).toEqual([1, 2]);                  // what is here is too old to go on with
  seedCpu('b', undefined, start + 200_000);
  expect(courseOf('b')).toEqual([1, 2]);
});

test('Home has the last ten minutes of a PC at once', () => {
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);
  const slow = { disks: [], temps: [], course: [81, ...Array.from({ length: ROOM - 1 }, () => 20)] };
  renderApp([], { topics: { live: live(false), slow } });
  expect(screen.getAllByText('last 10 minutes, highest 81 %')).toHaveLength(2);
});

test('a locked Face Guard waits for him only on a PC with a desktop, where its page is', async () => {
  const one = { pc: 'girni', page: 'girni', topics: { live: live(false), guard: { state: 'locked' } } } as const;      // its own page: that PC alone
  const first = renderApp([], { ...one, caps: { face_guard: true } });
  expect(await screen.findByText('Face Guard is locked')).toBeTruthy();
  first.unmount();
  renderApp([], { ...one, caps: { face_guard: true, gnome: false } });
  expect(screen.queryByText('Face Guard is locked')).toBeNull();
});

test('a hot graphics card leads to its own page, any other sensor to the list of them', () => {
  const card = { ...live(true), gpu: [{ name: 'RTX A5000', util: 90, temp_c: 93 }] };
  expect(needsOf('girni', { live: card })).toMatchObject([{ text: '93 °C', path: ['girni', 'overview', 'gpu'] }]);
  expect(needsOf('girni', { live: card, slow: { disks: [], temps: [{ label: 'NVMe', c: 95 }] } })).toMatchObject([{ text: '95 °C', path: ['girni', 'overview', 'disks'] }]);
});

test('Home puts the PCs side by side: the picture leads to the screen, a row to the thing that it names', async () => {
  const slow = { disks: [{ mount: '/', total: 100 * GB, used: 99 * GB }], temps: [] };
  renderApp([], { topics: { live: live(false), slow, terms: { rows: [term({ root: true })] } } });
  expect(screen.getAllByRole('button', { name: /^Screen of/ }).map((one) => one.getAttribute('aria-label'))).toEqual(['Screen of mercy', 'Screen of girni']);
  expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(3);
  await click('Disk almost fullmercy, 1 GB left');
  expect(currentPath()).toEqual(['mercy', 'overview', 'disks']);
  await act(async () => replace([]));
  const second = screen.getAllByRole('button', { name: /^buildroot/ })[1];
  expect([...second.querySelectorAll('code')].map((one) => one.textContent)).toEqual(['girni', '~/assist']);        // cut each for itself: a long name may not hide the PC
  expect(second.title).toBe('build: girni ~/assist');
  await act(async () => { fireEvent.click(second); });
  expect(currentPath()).toEqual(['girni', 'terminal', 't1']);
});

test('the figures of the only PC that answers stand below its own picture, the first or the second', async () => {
  const { links } = renderApp([]);
  const first = () => screen.getByRole('table').hasAttribute('data-first');
  await act(async () => links.mercy.tell('live', live(false)));
  expect(first()).toBe(true);
  await act(async () => links.girni.tell('live', live(true)));
  expect(first()).toBe(false);
  await act(async () => links.mercy.set({ state: 'locked', unlocked: false }));
  expect(within(screen.getByRole('table')).getByRole('columnheader', { name: /girni/ })).toBeTruthy();
  expect(first()).toBe(false);
});

test('what only one of two PCs has stands last, so that the rows of both are on one line', () => {
  const rows = (shared: boolean) => figuresOf({ live: live(shared), free: 40 * GB } as unknown as Facts).map(({ label }) => label);
  expect(rows(true)).toEqual([...rows(false), 'Graphics']);
});

test('from three PCs each has a row of figures of its own, so that they do not lie over each other on a phone', async () => {
  renderApp([], { topics: { live: live(false) }, more: ['attic'] });
  const rows = [...screen.getByRole('table').querySelectorAll('tbody tr')];
  expect(rows.map((row) => row.querySelector('th')!.textContent)).toEqual(['mercy', 'girni', 'attic']);
  await act(async () => { fireEvent.click(rows[2].querySelector('button')!); });
  expect(currentPath()).toEqual(['attic', 'overview', 'cpu']);
});

test('what is wrong with the bot is about all PCs: beside their figures it says where to go, not the name of one', async () => {
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);
  renderApp([], { topics: { live: live(false), pcs: { bot: { state: 'foreign' }, pcs: [] } } });
  await click('Another program uses your botYour PCs');
  expect(currentPath()).toEqual(['mercy', 'settings', 'pcs']);
});

test('on a wide page a PC that is off and never said anything has no figures, not a list of dashes', async () => {
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);
  const { links } = renderApp([]);
  expect(screen.getAllByRole('button', { name: /^CPU/ })).toHaveLength(2);
  await act(async () => links.girni.set({ state: 'offline', offlineSince: Date.now() }));
  expect(screen.getAllByRole('button', { name: /^CPU/ })).toHaveLength(1);
});

test('on a wide page what a PC works on stands once on Home, in its list, and elsewhere above the foot of the page', async () => {
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);
  const { links } = renderApp([]);
  await act(async () => links.mercy.set({ jobs: [{ id: 'j', title: 'Upgrade 3 packages', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.4, line: '', started: NOW, root: true }] }));
  const shown = () => screen.getAllByRole('button', { name: 'Upgrade 3 packages on mercy40 %' });
  expect(shown()).toHaveLength(1);
  await act(async () => replace(['mercy', 'settings']));
  expect(shown()).toHaveLength(1);
});

test('a PC whose figures cannot be read says so, and is not only missing from the table', async () => {
  const { links } = renderApp([], { topics: { live: new VpcError('failed', '') } });
  expect(screen.getAllByText('Its figures cannot be read just now.')).toHaveLength(2);
  await act(async () => links.girni.tell('live', live(true)));
  expect(screen.getAllByText('Its figures cannot be read just now.')).toHaveLength(1);
});

test('a minute of values that comes at once, after the PC or the phone slept, does not end the app', async () => {
  const { links } = renderApp([]);
  const broke = vi.fn((event: Event) => event.preventDefault());
  window.addEventListener('error', broke);
  vi.spyOn(console, 'error').mockImplementation(() => {});
  // Without `act`, which would put all of them into one drawing: a browser draws after each message.
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', false);
  for (let n = 0; n < 120; n += 1) {
    links.mercy.tell('live', { ...live(false), uptime_s: n });
    await Promise.resolve();
  }
  await new Promise((done) => { setTimeout(done, 50); });
  vi.unstubAllGlobals();
  window.removeEventListener('error', broke);
  expect(broke).not.toHaveBeenCalled();
  expect(screen.getAllByRole('button', { name: /^Screen of/ })).toHaveLength(2);
});

test('a browser in which the other PC is still locked offers to switch this one on: the PIN is asked for then', async () => {
  const { links } = renderApp([], { unlocked: false });
  await act(async () => { links.mercy.set({ state: 'locked' }); links.girni.set({ state: 'offline' }); });
  expect(screen.queryByText('girni cannot be started from here.')).toBeNull();
  await click('Switch on');
  expect(await screen.findByRole('heading', { name: 'Unlock mercy' })).toBeTruthy();
  await typePin();
  await sayYes();
  await waitFor(() => expect(links.mercy.ran).toContainEqual(expect.objectContaining({ id: 'power.wake', args: { name: 'girni' } })));
});

test('in the list of what was done, a line of another day says which day, not only the time', async () => {
  const row = (seq: number, ts: number) => ({ seq, ts, device: 'a', label: 'Phone', ev: 'unlock', detail: {} });
  const then = new Date(2026, 0, 3, 14, 5).getTime() / 1000;
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);          // the list is a computer's
  renderApp([], { act: (id) => (id === 'vpc.audit' ? { more: false, rows: [row(2, Date.now() / 1000), row(1, then)] } : true) });
  const list = await screen.findByRole('region', { name: 'Activity' });
  const times = [...list.querySelectorAll('time')].map((one) => one.textContent!);
  expect(times.filter((one) => /^\d\d:\d\d$/.test(one))).toHaveLength(2);          // today's, of both PCs
  expect(times.filter((one) => /3 Jan.*14:05$/.test(one))).toHaveLength(2);
});

test('the card of a PC that the web login does not show says where to change that, not the words of the other PC', async () => {
  const { links } = renderApp();
  await act(async () => { links.girni.set({ state: 'unpaired', ready: null, refusal: { code: 'not_shown', msg: 'mercy gives no pass for that PC.' } }); });
  expect(screen.getByText('girni does not show itself here yet. In the app inside Telegram: This app › Web login.')).toBeTruthy();
});

test('on a wide page a PC whose figures cannot be read has that sentence, and no column of dashes under it', () => {
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(1180);
  renderApp([], { topics: { live: new VpcError('failed', '') } });
  expect(screen.getAllByText('Its figures cannot be read just now.')).toHaveLength(2);
  expect(screen.queryAllByRole('button', { name: /^CPU/ })).toHaveLength(0);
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
