import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { renderApp } from '../../../core/testing.tsx';
import area from '../index.tsx';
import { be, DESK, place, point } from '../testing/fakes.ts';
import { last, pageState, usePage } from '../testing/page.tsx';

/** The panel of a computer, in the whole app at 1440 px: its edge moves like that of the mouse area. */
vi.mock('../picture/codecs.ts', async (original) => ({ ...await original<object>(), workingCodecs: async () => pageState.codecs }));
usePage();
beforeEach(() => {
  be('computer');
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { value: 1440, configurable: true });
});
afterEach(() => { delete (HTMLElement.prototype as { clientWidth?: number }).clientWidth; });

async function open() {
  const view = renderApp(['mercy', 'screen'], { areas: [area], topics: { monitors: { rows: DESK } }, act: (id) => (id === 'screen.open' ? { ticket: 'T' } : undefined) });
  const edge = await screen.findByRole('separator', { name: 'Width of the controls' });
  await waitFor(() => expect(last()?.readyState).toBe(1));
  await act(async () => { last().picture(1); });
  const panel = edge.parentElement!;
  const width = () => panel.style.getPropertyValue('--panel');
  const settle = () => {
    place(panel, 1440 - parseInt(width(), 10), 60, parseInt(width(), 10), 840);
    place(edge, 1440 - parseInt(width(), 10) - 12, 60, 24, 840);
  };
  settle();
  return { ...view, edge, width, settle };
}
const mouse = { mouse: true };

test('a press on a key of the panel does not take the keyboard away from the PC', async () => {
  await open();
  const press = new MouseEvent('pointerdown', { bubbles: true, cancelable: true });
  screen.getByRole('button', { name: 'Alt+Tab' }).dispatchEvent(press);
  expect(press.defaultPrevented).toBe(true);
});

test('it goes with the mouse from 240 to 480 px, also when something else is drawn meanwhile, and stays where it was put', async () => {
  const { edge, width, unmount } = await open();
  expect(width()).toBe('312px');
  act(() => { point(edge, 'pointerdown', 1128, 300, mouse); point(edge, 'pointermove', 1040, 300, mouse); });
  expect(width()).toBe('400px');
  act(() => { point(edge, 'pointermove', 1200, 300, { ...mouse, id: 9 }); });     // another finger on it
  expect(width()).toBe('400px');
  await act(async () => last().say({ t: 'presence', local_input: true, idle_s: 0, locked: false }));
  act(() => { point(edge, 'pointerup', 1040, 300, mouse); });
  expect(width()).toBe('400px');
  expect(edge.getAttribute('aria-valuenow')).toBe('400');
  act(() => { point(edge, 'pointerdown', 1128, 300, mouse); point(edge, 'pointermove', 100, 300, mouse); });
  expect(width()).toBe('480px');
  act(() => { point(edge, 'pointermove', 1430, 300, mouse); });
  expect(width()).toBe('240px');
  act(() => { point(edge, 'pointermove', 1100, 300, mouse); point(edge, 'pointerup', 1100, 300, mouse); });
  expect(last().input.filter(({ t }) => t === 'mv' || t === 'btn')).toEqual([]);
  unmount();
  expect((await open()).width()).toBe('340px');
});

test('a double click goes back to the default, and the arrow keys move it', async () => {
  const { edge, width } = await open();
  fireEvent.keyDown(edge, { key: 'ArrowLeft' });
  expect(width()).toBe('336px');
  for (let i = 0; i < 2; i += 1) act(() => { point(edge, 'pointerdown', 1104, 300, mouse); point(edge, 'pointerup', 1104, 300, mouse); });
  expect(width()).toBe('312px');
});

test('the words over the picture go while a sheet is open, or they show through it as a grey smudge', async () => {
  await open();
  expect(await screen.findByRole('button', { name: 'Click to control mercy' })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Paste to mercy' }));
  expect(screen.queryByText('Click to control mercy')).toBeNull();
});

test('keys go to the PC only while the picture has the focus, and the badge says which', async () => {
  await open();
  expect(await screen.findByText('Keyboard stays here')).toBeTruthy();
  fireEvent.keyDown(document.body, { key: 'a', code: 'KeyA' });
  expect(last().input.filter(({ t }) => t === 'key')).toEqual([]);
  fireEvent.click(await screen.findByRole('button', { name: 'Click to control mercy' }));
  expect(await screen.findByText('Keyboard goes to mercy')).toBeTruthy();
  const field = screen.getByLabelText('Keyboard of mercy');
  fireEvent.keyDown(field, { key: 'a', code: 'KeyA' });
  expect(last().sent.at(-1)).toEqual({ t: 'key', code: 'KeyA', down: true });
  expect(await screen.findByText('Ctrl+Alt+Shift takes the keyboard back.')).toBeTruthy();      // or nobody without a mouse gets out
  act(() => field.blur());
  expect(last().sent.at(-1)).toEqual({ t: 'release' });
  expect(await screen.findByText('Keyboard stays here')).toBeTruthy();
  expect(await screen.findByRole('button', { name: 'Click to control mercy' })).toBeTruthy();
});
