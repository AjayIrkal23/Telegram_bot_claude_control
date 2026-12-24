import { act, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import { enterTelegram, leaveTelegram } from '../../../core/testing/fakeTelegram.ts';
import { DESK, finger, place, point } from '../testing/fakes.ts';
import { last, open, pageState, usePage } from '../testing/page.tsx';

/** [Left] and [Right] on the page: when they are there, in which order, and that a call or a dead line lets go of them. */
vi.mock('../picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
let watchers: (() => void)[];
beforeEach(() => {
  watchers = [];
  vi.stubGlobal('ResizeObserver', class {
    run: () => void;
    constructor(run: () => void) { this.run = run; watchers.push(run); }
    observe() {} unobserve() {} disconnect() { watchers = watchers.filter((one) => one !== this.run); }
  });
});

const left = () => screen.getByRole('button', { name: 'Left mouse button' });
const kinds = () => last().input.slice(1).filter(({ t }) => t !== 'mv' && t !== 'rate').map((message) => (message.t === 'btn' ? `${message.down ? 'down' : 'up'} ${message.b}` : message.t));
const press = (id = 1) => { let hand!: ReturnType<typeof finger>; act(() => { hand = finger(left(), id, 60, 600); }); return hand; };

test('a call comes in while [Left] is held: it is let go before the pause, and the finger that is still there presses nothing afterwards', async () => {
  const handlers: Record<string, () => void> = {};
  enterTelegram();
  Object.assign(window.Telegram!.WebApp!, { onEvent: (name: string, run: () => void) => { handlers[name] = run; } });
  await open();
  const hand = press();
  await act(async () => handlers.deactivated());
  expect(kinds()).toEqual(['down 0', 'release', 'pause']);
  expect(left().dataset.down).toBeUndefined();
  await act(async () => handlers.activated());
  act(() => { hand.up(); });
  expect(kinds()).toEqual(['down 0', 'release', 'pause', 'resume']);
  act(() => { press().up(); });
  expect(kinds().slice(4)).toEqual(['down 0', 'up 0']);
  leaveTelegram();
});

test('the line dies while [Left] is held: the new one hears nothing of it', async () => {
  await open();
  const hand = press();
  await act(async () => last().close());
  expect(left().dataset.down).toBeUndefined();
  await waitFor(() => expect(pageState.sockets).toHaveLength(2));
  await waitFor(() => expect(last().readyState).toBe(1));
  act(() => { hand.up(); });
  expect(kinds()).toEqual([]);
});

test('below 120 px the buttons go, at 120 they are there, also while he drags the edge; sideways the height counts too', async () => {
  const lay = async (w: number, h: number) => {
    vi.stubGlobal('innerWidth', w);
    vi.stubGlobal('innerHeight', h);
    const view = await open();
    const edge = screen.getByRole('separator', { name: 'Size of the mouse area' });
    const split = edge.parentElement!;
    const size = (wide: number, high: number) => { place(split, 0, 0, wide, high); act(() => watchers.forEach((run) => run())); };
    return { ...view, edge, split, size };
  };
  const { edge, split, size, unmount } = await lay(390, 844);
  size(390, 600);
  const pull = (type: string, y: number) => { act(() => { point(edge, type, 200, y); }); return split.dataset.flat; };
  place(edge, 0, 278, 390, 44);
  pull('pointerdown', 300);
  expect(pull('pointermove', 480)).toBe('false');
  expect(pull('pointermove', 481)).toBe('true');
  expect(pull('pointermove', 470)).toBe('false');
  expect(pull('pointermove', 595)).toBe('true');                            // closed
  pull('pointermove', 470);
  pull('pointerup', 470);
  expect(split.dataset.flat).toBe('false');
  size(390, 500);                                                           // the phone's keyboard, a bar of the browser
  expect(split.dataset.flat).toBe('true');
  unmount();
  const turned = await lay(844, 390);
  turned.size(800, 300);
  expect(turned.split.dataset.flat).toBe('false');
  turned.size(800, 119);
  expect(turned.split.dataset.flat).toBe('true');
  turned.unmount();
  localStorage.setItem('vpc-screen:mercy', JSON.stringify({ sideways: 0 }));
  const closed = await lay(844, 390);
  closed.size(800, 300);
  expect(closed.split.dataset.flat).toBe('true');                           // no width at all: a screen reader must not find them
});

test('on a PC for the left hand they change places; without an answer they stand as usual', async () => {
  const names = () => [...screen.getByRole('group', { name: 'Mouse buttons' }).children].map(({ textContent }) => textContent);
  const answer = (rows: () => unknown) => ({ topics: { monitors: { rows: DESK } }, act: (id: string) => (id === 'screen.open' ? { ticket: 'T' } : id === 'settings.list' ? rows() : undefined) });
  let view = await open(answer(() => [{ id: 'left', value: true }]));
  await waitFor(() => expect(names()).toEqual(['Right', 'Left']));
  expect(view.link.ran.find(({ id }) => id === 'settings.list')!.args).toEqual({ panel: 'mouse' });
  act(() => { press().up(); });
  expect(kinds()).toEqual(['down 0', 'up 0']);                              // each is still the button that it says
  view.unmount();
  view = await open(answer(() => [{ id: 'left', value: false }]));
  expect(names()).toEqual(['Left', 'Right']);
  view.unmount();
  await open(answer(() => { throw new Error('no settings here'); }));
  expect(names()).toEqual(['Left', 'Right']);
});
