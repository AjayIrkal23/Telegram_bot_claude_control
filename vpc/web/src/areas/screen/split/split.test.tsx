import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { renderArea } from '../../../core/testing.tsx';
import { ScreenPage } from '../ScreenPage.tsx';
import { be, DESK, FakeSocket, place, point } from '../testing/fakes.ts';
import { besideKeyboard, panelAt, partAt, stepped, usualPart } from './split.ts';

/** The edge between picture and mouse area (his order of 23 December), at the sizes that ui-screen.md 2 names. */
vi.mock('../picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => ['jpeg'] }));
const UPRIGHT = 1 - (354 * 9 / 16 + 6) / 400;                                // the default at 360 px: the whole monitor in its frame
let socket: FakeSocket;
let watchers: (() => void)[];

test('the figures: both limits, closing, the light snap at the quarters, the arrow keys', () => {
  expect(partAt(400, 1000)).toBe(0.4);
  expect(partAt(950, 1000)).toBe(0.8);
  expect(partAt(149, 1000)).toBe(0);
  expect(partAt(150, 1000)).toBe(0.15);
  expect([partAt(262, 1000), partAt(263, 1000), partAt(488, 1000), partAt(487, 1000), partAt(745, 1000)]).toEqual([0.25, 0.263, 0.5, 0.487, 0.75]);
  expect([stepped(0.5, true), stepped(0.5, false), stepped(0.8, true), stepped(0.18, false), stepped(0, true), stepped(0, false)]).toEqual([0.55, 0.45, 0.8, 0, 0.15, 0]);
  expect([panelAt(100), panelAt(300.4), panelAt(900)]).toEqual([240, 300, 480]);
});

test('the default: upright right below the whole picture at full width, for every shape of a monitor; sideways 30 %', () => {
  const [free, hd] = [{ w: 390, h: 600 }, { w: 1920, h: 1080 }];
  expect((1 - usualPart(false, free, hd, 6)) * 600).toBeCloseTo(384 * 9 / 16 + 6);
  expect((1 - usualPart(false, free, { w: 3440, h: 1440 }, 0)) * 600).toBeCloseTo(390 * 1440 / 3440);
  expect(usualPart(false, free, { w: 5120, h: 1080 }, 0)).toBe(0.8);          // so low that the area would be too large
  expect(usualPart(false, free, { w: 1080, h: 1920 }, 0)).toBe(0.15);         // on its end: higher than the room
  expect(usualPart(true, free, hd, 6)).toBe(0.3);
});

test('with the phone\'s keyboard the picture keeps its size, and the area is never smaller than 15 %', () => {
  expect(besideKeyboard(0.5, 600, 400)).toBeCloseTo(0.25);
  expect(besideKeyboard(0.5, 600, 320)).toBe(0.15);
  expect([besideKeyboard(0, 600, 300), besideKeyboard(0, 600, 650)]).toEqual([0, 0]);
  expect(besideKeyboard(0.5, 600, 650)).toBeCloseTo(1 - 300 / 650);          // the bars of the app are gone and no keys take their room: one of metal, or one that floats
});

beforeEach(() => {
  watchers = [];
  vi.stubGlobal('ResizeObserver', class {
    run: () => void;
    constructor(run: () => void) { this.run = run; watchers.push(run); }
    observe() {} unobserve() {} disconnect() { watchers = watchers.filter((one) => one !== this.run); }
  });
  vi.stubGlobal('WebSocket', class extends FakeSocket { constructor() { super(); socket = this; queueMicrotask(() => this.open()); } });
  vi.stubGlobal('createImageBitmap', async () => ({ width: 1280, height: 720, close() {} }));
  be('phone');
});
afterEach(() => { vi.unstubAllGlobals(); be('computer'); });

/** The page with a split of this size at (0, 100). */
async function open(w: number, h: number, pc = 'mercy') {
  vi.stubGlobal('innerWidth', w);
  vi.stubGlobal('innerHeight', h);
  const view = renderArea(<ScreenPage />, { pc, topics: { monitors: { rows: DESK } }, act: (id) => (id === 'screen.open' ? { ticket: 'T' } : undefined) });
  await waitFor(() => expect(socket?.readyState).toBe(1));
  await act(async () => { socket.picture(1); });
  await waitFor(() => expect(screen.queryByText('Connecting…')).toBeNull());
  const edge = screen.getByRole('separator', { name: 'Size of the mouse area' });
  const split = edge.parentElement!;
  const free = w > h ? { w, h: 300 } : { w, h: 400 };
  const size = (wide: number, high: number) => {
    place(split, 0, 100, wide, high);
    Object.defineProperties(split, { clientWidth: { value: wide, configurable: true }, clientHeight: { value: high, configurable: true } });
    act(() => watchers.forEach((run) => run()));
  };
  place(split.querySelector('[data-cut]')!, 3, 103, free.w - 6, 100);         // the picture in its frame
  size(free.w, free.h);
  place(edge, 0, 100 + free.h / 2 - 22, free.w, 44);
  return { ...view, edge, split, free, size, part: () => Number(split.style.getPropertyValue('--part')), sideways: w > h };
}
type Page = Awaited<ReturnType<typeof open>>;
/** Drags the edge so that the area is `part` of the free room; `up` false keeps the finger down. */
function drag({ edge, free, sideways, split }: Page, parts: number[], up = true) {
  const at = (part: number): [number, number] => (sideways ? [free.w * (1 - part), 250] : [w2(free.w), 100 + free.h * (1 - part)]);
  const now = Number(split.style.getPropertyValue('--part'));
  const [x, y] = at(now);
  place(edge, x - 22, y - 22, 44, 44);
  act(() => { point(edge, 'pointerdown', x, y); });
  for (const part of parts) act(() => { point(edge, 'pointermove', ...at(part)); });
  if (up) act(() => { point(edge, 'pointerup', ...at(parts.at(-1)!)); });
}
const w2 = (w: number) => w / 2;
const input = () => socket.input.slice(1).filter(({ t }) => t !== 'rate');          // the first is the ticket

test.each([[360, 640, UPRIGHT], [430, 932, 1 - (424 * 9 / 16 + 6) / 400], [844, 390, 0.3]])('at %i x %i it goes with the finger, closes and opens, and nothing of it reaches the PC', async (w, h, usual) => {
  const page = await open(w, h);
  expect(page.part()).toBeCloseTo(usual, 5);
  expect(page.edge.getAttribute('aria-valuenow')).toBe(String(Math.round(usual * 100)));
  drag(page, [0.42], false);
  expect(page.part()).toBeCloseTo(0.42);                                    // while the finger is still down
  act(() => { point(page.edge, 'pointermove', 0, 0); });
  expect(page.part()).toBe(0.8);
  act(() => { point(page.edge, 'pointerup', 0, 0); });
  drag(page, [0.3, 0.1]);
  expect(page.part()).toBe(0);
  expect(page.split.dataset.closed).toBe('true');
  expect(screen.getByRole('separator', { name: 'Size of the mouse area' })).toBe(page.edge);
  drag(page, [0.1, 0.35]);
  expect(page.part()).toBeCloseTo(0.35);
  expect(page.edge.getAttribute('aria-valuenow')).toBe('35');
  expect(input()).toEqual([]);
});

test('a finger that began on the mouse area never moves the edge, one that began on the edge never moves the pointer', async () => {
  const page = await open(360, 640);
  const area = screen.getByRole('group', { name: 'Mouse area' });
  act(() => { point(area, 'pointerdown', 100, 400); point(page.edge, 'pointermove', 100, 200); point(area, 'pointermove', 100, 200); point(area, 'pointerup', 100, 200); });
  expect(page.part()).toBeCloseTo(UPRIGHT, 5);
  const before = input().length;
  act(() => { point(page.edge, 'pointerdown', 100, 300); point(area, 'pointermove', 160, 340); point(area, 'pointerup', 160, 340); point(page.edge, 'pointerup', 100, 300); });
  expect(input()).toHaveLength(before);
});

test('two taps go back to the default; one does nothing', async () => {
  const page = await open(360, 640);
  drag(page, [0.3]);
  const tap = () => act(() => { point(page.edge, 'pointerdown', 180, 400); point(page.edge, 'pointerup', 180, 400); });
  tap();
  expect(page.part()).toBeCloseTo(0.3);
  tap();
  expect(page.part()).toBeCloseTo(UPRIGHT, 5);
  page.size(360, 500);                                                       // the default itself, not the place where it was then
  expect(page.part()).toBeCloseTo(1 - (1 - UPRIGHT) * 400 / 500, 5);
});

test('the default is no fixed place: it goes with the room, until he has moved the edge', async () => {
  const page = await open(360, 640);
  page.size(360, 500);
  expect(page.part()).toBeCloseTo(1 - (1 - UPRIGHT) * 400 / 500, 5);
  drag({ ...page, free: { w: 360, h: 500 } }, [0.4]);
  page.size(360, 450);
  expect(page.part()).toBeCloseTo(0.4);
});

test('the arrow keys move it by 5 %', async () => {
  const page = await open(360, 640);
  page.edge.focus();
  fireEvent.keyDown(page.edge, { key: 'ArrowUp' });
  expect(page.part()).toBe(0.54);
  fireEvent.keyDown(page.edge, { key: 'ArrowDown' });
  fireEvent.keyDown(page.edge, { key: 'ArrowDown' });
  expect(page.part()).toBe(0.44);
  fireEvent.keyDown(page.edge, { key: 'Home' });
  expect(page.part()).toBeCloseTo(UPRIGHT, 5);
  expect(input()).toEqual([]);
});

test('the place is kept for each PC, and for upright and sideways apart', async () => {
  let page = await open(360, 640);
  drag(page, [0.35]);
  page.unmount();
  page = await open(844, 390);
  expect(page.part()).toBe(0.3);
  drag(page, [0.6]);
  page.unmount();
  page = await open(360, 640, 'girni');
  expect(page.part()).toBeCloseTo(UPRIGHT, 5);
  page.unmount();
  page = await open(360, 640);
  expect(page.part()).toBeCloseTo(0.35);
  page.unmount();
  page = await open(844, 390);
  expect(page.part()).toBeCloseTo(0.6);
});

test('with the phone\'s keyboard open the area shrinks, and returns to its place afterwards', async () => {
  const page = await open(360, 640);
  act(() => screen.getByLabelText('Keyboard of mercy').focus());
  page.size(360, 260);
  expect(page.part()).toBeCloseTo(1 - (1 - UPRIGHT) * 400 / 260);
  page.size(360, 210);
  expect(page.part()).toBe(0.15);
  drag({ ...page, free: { w: 360, h: 210 } }, [0.4]);                       // he may move it there too, but only for so long
  expect(page.part()).toBeCloseTo(0.4);
  page.size(360, 208);
  expect(page.part()).toBeCloseTo(0.4);
  act(() => screen.getByLabelText('Keyboard of mercy').blur());
  page.size(360, 400);
  expect(page.part()).toBeCloseTo(UPRIGHT, 5);
});

/** Gives the picture this room and says how wide it is drawn. */
const picture = ({ split }: Page, w: number, h: number) => {
  const canvas = split.querySelector<HTMLCanvasElement>('[data-cut] > canvas')!;
  place(canvas.parentElement!, 0, 100, w, h);
  act(() => watchers.forEach((run) => run()));
  return () => Math.round(parseFloat(canvas.style.width));
};

test('with more room than the monitor needs the picture comes closer; [Whole] ends that for this PC only', async () => {
  let page = await open(430, 932);
  let width = picture(page, 424, 400);
  await waitFor(() => expect(width()).toBe(711));                           // it fills the height
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  fireEvent.click(await screen.findByRole('switch', { name: 'Whole' }));
  await waitFor(() => expect(width()).toBe(424));
  page.unmount();
  page = await open(430, 932);
  width = picture(page, 424, 400);
  expect(width()).toBe(424);
  page.unmount();
  page = await open(430, 932, 'girni');
  width = picture(page, 424, 400);
  await waitFor(() => expect(width()).toBe(711));
  page.unmount();
  page = await open(844, 390, 'girni');                                     // sideways it is the width that is filled
  width = picture(page, 800, 300);
  await waitFor(() => expect(width()).toBe(800));
});

test('what he has pinched stays until he moves the edge, and the PC sends what is closer sharp', async () => {
  const page = await open(430, 932);
  vi.stubGlobal('devicePixelRatio', 3);
  const width = picture(page, 424, 400);
  const box = page.split.querySelector('[data-cut]')!;
  await waitFor(() => expect(socket.sent.findLast(({ t }) => t === 'rate')).toMatchObject({ maxw: 1920 }));    // 711 px are 2133 of the display
  act(() => {
    point(box, 'pointerdown', 100, 300, { id: 1 }); point(box, 'pointerdown', 300, 300, { id: 2 });
    point(box, 'pointermove', 60, 300, { id: 1 }); point(box, 'pointermove', 20, 300, { id: 1 });
    point(box, 'pointerup', 20, 300, { id: 1 }); point(box, 'pointerup', 300, 300, { id: 2 });
  });
  const pinched = width();
  expect(pinched).toBeGreaterThan(760);
  picture(page, 424, 380);
  expect(width()).toBe(pinched);
  drag(page, [0.45]);
  await waitFor(() => expect(width()).toBe(Math.round(380 * 16 / 9)));
});

test('one word about the size of the picture for each drag, 200 ms after its end', async () => {
  const page = await open(430, 932);
  vi.stubGlobal('devicePixelRatio', 4);
  const box = page.split.querySelector('canvas')!.parentElement!;
  const rates = () => socket.sent.filter(({ t }) => t === 'rate').length;
  vi.useFakeTimers();
  place(box, 0, 100, 424, 400);
  drag(page, [0.45, 0.4, 0.35, 0.3, 0.28], false);
  vi.advanceTimersByTime(2000);
  expect(rates()).toBe(0);
  act(() => { point(page.edge, 'pointerup', 180, 400); });
  vi.advanceTimersByTime(190);
  expect(rates()).toBe(0);
  vi.advanceTimersByTime(20);
  expect(rates()).toBe(1);
  vi.advanceTimersByTime(5000);
  expect(rates()).toBe(1);
});
