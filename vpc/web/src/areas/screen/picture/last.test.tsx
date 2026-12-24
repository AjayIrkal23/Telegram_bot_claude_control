import { act, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { replace } from '../../../core/state/nav.ts';
import { renderApp } from '../../../core/testing.tsx';
import area from '../index.tsx';
import { DESK } from '../testing/fakes.ts';
import { last, pageState, tell, usePage } from '../testing/page.tsx';

/** What Home shows of a PC after he has seen its screen, and everything that takes it away again. In the whole app, from page to page. */
vi.mock('./codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
const plain = HTMLCanvasElement.prototype.getContext;
let sizes: number[][];
let hold: ((ready: () => void) => void) | null;                              // a picture that takes its time

beforeEach(() => {
  [sizes, hold] = [[], null];
  HTMLCanvasElement.prototype.getContext = (() => ({ drawImage: () => {} })) as never;
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function made(this: HTMLCanvasElement, done) {
    sizes.push([this.width, this.height]);
    const ready = () => done(new Blob(['x']));
    if (hold) hold(ready); else ready();
  });
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => `blob:${sizes.length}`, revokeObjectURL: vi.fn() }));
});
afterEach(() => { HTMLCanvasElement.prototype.getContext = plain; vi.restoreAllMocks(); });

const session = (locked: boolean, idle_s: number | null = 3) => ({ locked, idle_s });
const shown = () => [...document.querySelectorAll('img')].map((one) => one.getAttribute('src'));
const home = () => act(async () => replace([]));
const picture = (seq: number) => act(async () => { last().picture(seq); });

/** The live screen of mercy with its first picture, which is kept at once. */
async function open(topics: Record<string, unknown> = {}) {
  const view = renderApp(['mercy', 'screen'], {
    areas: [area], act: (id) => (id === 'screen.open' ? { ticket: 'T' } : undefined),
    topics: { monitors: { rows: DESK }, sessions: { rows: [session(false)] }, guard: { state: 'unlocked' }, ...topics }, caps: { face_guard: true },
  });
  await waitFor(() => expect(last()?.readyState).toBe(1));
  await picture(1);
  await waitFor(() => expect(screen.queryByText('Connecting…')).toBeNull());
  return { ...view, mercy: view.links.mercy };
}

test('Home shows what he saw last, at most 640 px wide, also when he leaves right after the last change', async () => {
  await open();
  await waitFor(() => expect(sizes).toEqual([[640, 360]]));                 // for a question that comes while he looks
  await picture(2);
  await act(async () => { await new Promise((done) => { setTimeout(done, 40); }); });
  expect(sizes).toHaveLength(1);                                            // not at every picture
  await home();
  await waitFor(() => expect(shown()).toEqual(['blob:2']));
  expect(sizes).toHaveLength(2);
});

test.each<[string, (mercy: Awaited<ReturnType<typeof open>>['mercy']) => void]>([
  ['somebody locks the desktop', (mercy) => mercy.tell('sessions', { rows: [session(true)] })],
  ['Face Guard closes the PC', (mercy) => mercy.tell('guard', { state: 'locked' })],
  ['the app is locked', (mercy) => mercy.set({ unlocked: false })],
  ['the PC forgets this device', (mercy) => mercy.set({ state: 'unpaired', unlocked: false })],
])('it goes from Home when %s, and does not come back by itself', async (_, happens) => {
  const { mercy } = await open();
  await picture(2);
  await home();
  await waitFor(() => expect(shown()).toHaveLength(1));
  await act(async () => happens(mercy));
  expect(shown()).toEqual([]);
  await act(async () => {
    mercy.set({ state: 'ready', unlocked: true });
    mercy.tell('sessions', { rows: [session(false)] });
    mercy.tell('guard', { state: 'unlocked' });
  });
  expect(shown()).toEqual([]);
});

test('the locked session of a colleague does not count, that of the shown desktop does', async () => {
  const { mercy } = await open({ sessions: { rows: [session(true, null), session(false)] } });
  await picture(2);
  await home();
  await waitFor(() => expect(shown()).toHaveLength(1));
  await act(async () => mercy.tell('sessions', { rows: [session(true, null), session(true)] }));
  expect(shown()).toEqual([]);
});

test('on the live screen: the desktop is locked, or Face Guard holds it. Nothing is kept from then on, until a new picture comes', async () => {
  for (const ends of [{ t: 'closed', reason: 'locked' }, { t: 'closed', reason: 'logout' }, { t: 'control', granted: false, reason: 'face_guard' }] as const) {
    const { unmount } = await open();
    await waitFor(() => expect(sizes).toHaveLength(1));
    await picture(2);
    await tell(ends);
    if (ends.t === 'control') await picture(3);                             // the PC goes on showing what covers the desktop
    await home();
    expect([sizes.length, shown()], JSON.stringify(ends)).toEqual([1, []]);
    unmount();
    sizes = [];
  }
  await open();
  await tell({ t: 'control', granted: false, reason: 'face_guard' });
  await tell({ t: 'control', granted: true, reason: null });
  await picture(4);
  await home();
  await waitFor(() => expect(shown()).toHaveLength(1));
});

test('it is locked while the picture is being made: it never arrives', async () => {
  const { mercy } = await open();
  await waitFor(() => expect(sizes).toHaveLength(1));
  let ready = () => {};
  hold = (then) => { ready = then; };
  await picture(2);
  await home();
  await act(async () => mercy.tell('sessions', { rows: [session(true)] }));
  await act(async () => ready());
  expect(sizes).toHaveLength(2);
  expect(shown()).toEqual([]);
});

test('with All it is the main monitor, and only that one', async () => {
  await open();
  await waitFor(() => expect(sizes).toHaveLength(1));
  await act(async () => screen.getByRole('button', { name: /Choose another monitor/ }).click());
  await act(async () => (await screen.findByRole('button', { name: 'All' })).click());
  await waitFor(() => expect(pageState.sockets).toHaveLength(4));
  sizes = [];
  await act(async () => pageState.sockets.slice(1).forEach((one) => one.picture(1)));
  await home();
  await waitFor(() => expect(shown()).toHaveLength(1));
  expect(sizes).toHaveLength(1);
});
