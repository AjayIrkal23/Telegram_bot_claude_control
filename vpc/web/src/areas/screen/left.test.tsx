import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { holdToConfirm } from '../../core/testing.tsx';
import { DESK, point } from './testing/fakes.ts';
import { button, last, open, opened, pageState, says, tell, usePage } from './testing/page.tsx';

/** What must not stay behind: an unseen stream of a page that was left, and a click at a place that he was never shown. */
vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
afterEach(() => { localStorage.clear(); vi.useRealTimers(); delete (document as { visibilityState?: string }).visibilityState; });

const mark = () => document.querySelector('canvas[role="img"]')!.nextElementSibling as HTMLElement;
const alive = () => pageState.sockets.filter(({ readyState }) => readyState < 3).length;

for (const [desktop, cursor] of [['Wayland', 'frame'], ['X11 with the pointer on another monitor', 'client']] as const) {
  test(`${desktop}: the ring shows from the first picture where a tap will go, and looking sends no input`, async () => {
    await open();
    await tell({ t: 'video', codec: 'jpeg', w: 1920, h: 1080, monitor: 'DP-4', cursor });
    await act(async () => { last().picture(2); });
    expect(mark().hidden).toBe(false);
    expect(last().input.filter(({ t }) => t === 'mv' || t === 'btn')).toEqual([]);
    const area = screen.getByRole('group', { name: 'Mouse area' });
    await act(async () => { point(area, 'pointerdown', 40, 40); point(area, 'pointerup', 40, 40); });
    expect(last().input).toContainEqual({ t: 'mv', x: 0.5, y: 0.5 });
  });
}

test('with "Touch" a tap goes where the finger is, so no ring is put on the picture', async () => {
  localStorage.setItem('vpc-screen:mercy', JSON.stringify({ mode: 'touch' }));
  await open();
  expect(mark().hidden).toBe(true);
});

test('"Touch" on a still desktop, then "Trackpad": the ring stands at once, with no new picture and nothing sent', async () => {
  localStorage.setItem('vpc-screen:mercy', JSON.stringify({ mode: 'touch' }));
  await open();
  fireEvent.click(await button('More'));
  fireEvent.click(await button(/Fingers/));
  fireEvent.click(await screen.findByRole('tab', { name: 'Trackpad' }));
  await waitFor(() => expect(screen.getByRole('group', { name: 'Mouse area' })).toBeTruthy());
  expect(mark().hidden).toBe(false);
  expect(last().input.filter(({ t }) => t === 'mv' || t === 'btn')).toEqual([]);
});

/** The desktop is locked, he has pressed [Unlock] and given the PIN, and the PC has not answered yet. */
async function unlocking() {
  let answer!: (value: unknown) => void;
  const view = await open({ act: (id) => (id === 'screen.open' ? { ticket: 'T' } : id === 'power.unlock' ? new Promise((done) => { answer = done; }) : undefined) });
  await tell({ t: 'closed', reason: 'locked' });
  await says('mercy\'s desktop is locked.');
  fireEvent.click(await button('Unlock mercy\'s desktop'));
  await holdToConfirm();
  await waitFor(() => expect(screen.getByRole('button', { name: '2' })).toBeTruthy());
  for (const digit of '246813') fireEvent.click(screen.getByRole('button', { name: digit }));
  fireEvent.click(document.querySelector('dialog [data-kind="primary"]')!);
  await waitFor(() => expect(answer).toBeTruthy());
  return { view, unlock: () => act(async () => { answer(true); await new Promise((done) => { setTimeout(done, 50); }); }) };
}
const monitor = async (name: string) => { fireEvent.click(await button(/Choose another monitor/)); fireEvent.click(await button(name)); };

test('the page is left while Unlock runs: the late answer opens no stream', async () => {
  const { view, unlock } = await unlocking();
  view.unmount();
  await unlock();
  expect(alive()).toBe(0);
  expect(opened(view.link)).toEqual(['DP-4']);
});

test('another monitor is chosen three times while Unlock runs: only the last one has a stream', async () => {
  const { view, unlock } = await unlocking();
  for (const name of ['TCL', 'LG', 'TCL']) await monitor(name);
  await waitFor(() => expect(opened(view.link).at(-1)).toBe('HDMI-2'));
  const before = opened(view.link);
  await unlock();
  expect(opened(view.link)).toEqual(before);
  expect(alive()).toBe(1);
});

test('left and back, other monitors, "All", lock, hidden app, each with a broken line: one stream, or none after leaving', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const wait = () => act(async () => { await vi.advanceTimersByTimeAsync(12_000); });
  const cut = () => act(async () => { last().close(); });
  const show = (state: 'hidden' | 'visible') => act(async () => {
    Object.defineProperty(document, 'visibilityState', { value: state, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  const sessions = (locked: boolean) => ({ rows: [{ locked, idle_s: 0 }] });
  const options = { topics: { monitors: { rows: DESK }, sessions: sessions(true) } };

  let view = await open(options);
  await cut();
  view.unmount();
  view = await open(options);
  await wait();
  expect(alive()).toBe(1);

  for (const name of ['TCL', 'LG', 'Samsung']) {
    await cut();
    await monitor(name);
    await wait();
    expect(alive()).toBe(1);
  }
  await monitor('All');
  await wait();
  expect(alive()).toBe(DESK.length);
  fireEvent.click(await button('Open TCL'));
  await wait();
  expect(alive()).toBe(1);

  await tell({ t: 'closed', reason: 'locked' });
  await wait();
  expect(alive()).toBe(0);
  await act(async () => view.link.tell('sessions', sessions(false)));
  await wait();
  expect(alive()).toBe(1);

  await show('hidden');
  await show('visible');
  await cut();
  await wait();
  expect(alive()).toBe(1);
  await show('hidden');
  await cut();
  await wait();
  expect(alive()).toBe(0);
  await show('visible');
  await wait();
  expect(alive()).toBe(1);

  await cut();
  view.unmount();
  const count = pageState.sockets.length;
  await wait();
  expect([alive(), pageState.sockets.length]).toEqual([0, count]);
});
