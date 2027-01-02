import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { holdToConfirm, typePin } from '../../core/testing.tsx';
import { enterTelegram, leaveTelegram } from '../../core/testing/fakeTelegram.ts';
import { MonitorMap } from './parts/MonitorMap.tsx';
import { be, DESK } from './testing/fakes.ts';
import { button, last, open, opened, pageState, says, tell, usePage } from './testing/page.tsx';

/** The page as he sees it: every state of the table in ui-screen.md 1 with its one next step. */
vi.mock('./picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();

test('it opens the first monitor of the desk, then the one that he chose', async () => {
  const { link, unmount } = await open();
  expect(opened(link)).toEqual(['DP-4']);
  expect(last().sent[0]).toEqual({ ticket: 'T' });
  fireEvent.click(await button(/^Samsung/));
  fireEvent.click(await button('LG'));
  await waitFor(() => expect(opened(link)).toEqual(['DP-4', 'HDMI-3']));
  expect(pageState.sockets[0].readyState).toBe(3);
  unmount();
  const again = await open();
  expect(opened(again.link)).toEqual(['HDMI-3']);
});

test('another monitor in full screen: it stays full, and the old picture is gone at once', async () => {
  const { container } = await open();
  fireEvent.click(await button('Full screen'));
  await button('Back');
  const canvas = container.querySelector('canvas')!;
  canvas.width = 1280;                                                      // jsdom draws nothing
  fireEvent.click(await button(/Choose another monitor/));
  fireEvent.click(await button('LG'));
  expect(canvas.width).toBe(0);
  await waitFor(() => expect(pageState.sockets).toHaveLength(2));
  expect(pageState.sockets[0].readyState).toBe(3);
  await button('Leave full screen');
});

test('All shows one small picture for each monitor, as they stand on the desk, and a tap opens one', async () => {
  const { link } = await open();
  fireEvent.click(await button(/Choose another monitor/));
  fireEvent.click(await button('All'));
  await waitFor(() => expect(pageState.sockets).toHaveLength(4));
  expect(link.ran.filter(({ id }) => id === 'screen.open').slice(1).map(({ args }) => [args.monitor, args.maxw, args.fps, args.kbit])).toEqual(DESK.map(({ id }) => [id, 640, 10, 500]));
  const tiles = DESK.map(({ name }) => screen.getByRole('button', { name: `Open ${name}` }).parentElement!.style.getPropertyValue('--x'));
  expect(tiles.map((left) => Math.round(parseFloat(left)))).toEqual([0, 33, 67]);
  fireEvent.click(screen.getByRole('button', { name: 'Open TCL' }));
  await waitFor(() => expect(opened(link).at(-1)).toBe('HDMI-2'));
  expect(pageState.sockets.slice(1, 4).every(({ readyState }) => readyState === 3)).toBe(true);
});

// The mark says "Keyboard goes to mercy" and shrinks to "mercy" when the keyboard is let go: a click beside the short words was lost.
test('on a computer\'s whole display a press on the mark keeps the keyboard until the controls are open', async () => {
  be('computer');
  await open();
  fireEvent.click(await button('Full screen'));
  const mark = await screen.findByTitle('Controls');
  expect(fireEvent.pointerDown(mark)).toBe(false);                           // the default, which would move the focus, is held back
  fireEvent.click(mark);
  await button('Leave full screen');
});

test('a monitor on its end is marked in the map, so that its name can stand along it', () => {
  const [wide] = DESK;
  render(<MonitorMap rows={[{ ...wide, id: 'a', name: 'Upright', w: 1080, h: 1920 }, { ...wide, id: 'b', name: 'Wide' }]} chosen="b" onChoose={() => {}} />);
  expect(screen.getByRole('button', { name: 'Upright' }).parentElement!.hasAttribute('data-upright')).toBe(true);
  expect(screen.getByRole('button', { name: 'Wide' }).parentElement!.hasAttribute('data-upright')).toBe(false);
});

test('a name that its place in the map cannot hold stands below the map in full', () => {
  // jsdom lays nothing out: the place of the long name is lower than its text.
  vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(30);
  vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockImplementation(function (this: Element) { return this.textContent!.length > 20 ? 90 : 30; });
  const long = 'A very long name of a monitor (HDMI-A-1)';
  render(<MonitorMap rows={[{ ...DESK[0], id: 'a', name: long }, { ...DESK[0], id: 'b', name: 'Short' }]} chosen="b" onChoose={() => {}} />);
  expect(screen.getAllByText(long)).toHaveLength(2);                           // in its place, cut, and whole below
  expect(screen.getAllByText('Short')).toHaveLength(1);
});

test('a PC with one monitor offers no other', async () => {
  await open({ pc: 'girni', topics: { monitors: { rows: [DESK[0]] } } });
  expect(screen.queryByRole('button', { name: /Choose another monitor/ })).toBeNull();
  expect(screen.getByText('TCL')).toBeTruthy();
});

test('locked desktop: Unlock asks, takes the PIN and opens the picture again', async () => {
  const { link } = await open();
  await tell({ t: 'closed', reason: 'locked' });
  await says('mercy\'s desktop is locked.');
  fireEvent.click(await button('Unlock mercy\'s desktop'));
  await holdToConfirm();
  await waitFor(() => expect(screen.getByRole('button', { name: '2' })).toBeTruthy());
  for (const digit of '246813') fireEvent.click(screen.getByRole('button', { name: digit }));         // `typePin` would find our own [Unlock] too
  fireEvent.click(document.querySelector('dialog [data-kind="primary"]')!);
  await waitFor(() => expect(link.ran.map(({ id }) => id).filter((id) => id !== 'settings.list')).toEqual(['screen.open', 'power.unlock', 'screen.open']));
});

test('locked desktop: when somebody unlocks it at the PC, the picture comes by itself', async () => {
  const sessions = (locked: boolean) => ({ rows: [{ locked }] });
  const { link } = await open({ topics: { monitors: { rows: DESK }, sessions: sessions(true) } });
  await tell({ t: 'closed', reason: 'locked' });
  await says('mercy\'s desktop is locked.');
  await act(async () => link.tell('sessions', sessions(false)));
  await waitFor(() => expect(pageState.sockets).toHaveLength(2));
});

test('Face Guard, only looking, somebody at the desk: a banner with its button', async () => {
  const { link } = await open();
  await tell({ t: 'control', granted: false, reason: 'face_guard' });
  await says('Face Guard is locked. Your input is held.');
  fireEvent.click(await button('Unlock Face Guard on mercy'));
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran.at(-1)!.id).toBe('guard.unlock'));
  await tell({ t: 'control', granted: false, reason: 'view_only' });
  await says('Looking only.');
  fireEvent.click(await button('Take control'));
  expect(last().sent.at(-1)).toEqual({ t: 'take_control' });
  await tell({ t: 'control', granted: false, reason: 'local_user' });
  await says('A person is using mercy. Input is held.');
  fireEvent.click(await button('Take over'));
  await tell({ t: 'control', granted: true, reason: null });
  await tell({ t: 'presence', local_input: true, idle_s: 0, locked: false });
  await says('Somebody is typing at mercy.');
  await tell({ t: 'presence', local_input: false, idle_s: 11, locked: false });
  expect(screen.queryByText(/Somebody is typing/)).toBeNull();
});

test('nobody logged in, no monitor, no codec, too many screens, a locked app', async () => {
  let view = await open({ pc: 'girni', caps: { desktop: false }, topics: { monitors: { rows: [] } } }, false);
  await says('Nobody is logged in at girni, so there is no desktop.');
  view.unmount();

  pageState.codecs = [];
  view = await open({}, false);
  await says('This browser cannot show the live screen. Try Chrome or Edge.');
  view.unmount();

  enterTelegram();
  view = await open({}, false);
  await says('This app cannot show the screen here. Open in a browser.');
  await button('Open in browser');
  view.unmount();
  leaveTelegram();

  pageState.codecs = ['jpeg'];
  view = await open({ act: () => { throw new VpcError('busy', '4 screens are open already. Close one first.'); } }, false);
  await says('4 screens are open already. Close one first.');
  await button('Try again');
  view.unmount();

  let locked = true;
  view = await open({ act: () => { if (locked) throw new VpcError('locked', ''); return { ticket: 'T' }; } }, false);
  await says('mercy is locked.');
  locked = false;
  fireEvent.click(await button('Unlock mercy'));
  await waitFor(() => expect(pageState.sockets).toHaveLength(1));
});

test('no answer: after 10 seconds there is "Try again"', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { link } = await open({ act: () => new Promise(() => {}) }, false);
  await says('Connecting…');
  await act(async () => { await vi.advanceTimersByTimeAsync(10_100); });
  await says('mercy has not answered.');
  fireEvent.click(await button('Try again'));
  await waitFor(() => expect(opened(link)).toHaveLength(2));
});

test('the way of the picture is said, and the server\'s way in full under More', async () => {
  await open();
  await says('Through the server');
  fireEvent.click(await button('More'));
  await says('Through the server (about 0.4 s)');
});
