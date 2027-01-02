import { act, render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { expect, test, vi } from 'vitest';
import { KeyRow } from '../kit/Lists.tsx';
import { Screen } from '../kit/Screen.tsx';
import { toast, toasts } from '../state/overlays.ts';
import { Toasts } from './Overlays.tsx';

/** A page with a bar at its foot, as high above the end of the window as said. */
function shown(page: ReactNode, find: () => Element, from: number): HTMLElement {
  render(<>{page}<Toasts /></>);
  find().getBoundingClientRect = () => ({ top: window.innerHeight - from, height: 40 }) as DOMRect;
  act(() => toast('Saved.'));
  return screen.getByRole('status', { hidden: true });        // jsdom has no popover, so it counts it as hidden
}

test.each([
  ['the row of keys', <KeyRow keys={[{ id: 'Tab', label: 'Tab' }]} onKey={() => {}} />, () => screen.getByRole('toolbar')],
  ['Files, Code and Terminal', <div data-room="phone"><div /><div role="toolbar" data-testid="foot"><button type="button">Files</button></div></div>, () => screen.getByTestId('foot')],
  ['the line of a terminal', <><div data-keys="pc" /><div data-testid="typing" /></>, () => screen.getByTestId('typing')],
  ['the keys at the foot of a page', <Screen bottom={<button type="button">Upgrade all</button>}>x</Screen>, () => screen.getByRole('button').parentElement!],
  ['a bar that a page marks itself', <Screen fill><div><div /><div data-testid="bar" data-foot><button type="button">Empty the trash</button></div></div></Screen>, () => screen.getByTestId('bar')],
  ['the chip of the live screen', <div data-keys="pc"><button type="button"><span data-testid="chip">Click to control mercy</span></button></div>, () => screen.getByTestId('chip')],
])('a short message stands above %s', (_, page, find) => {
  expect(shown(page, find, 96).style.getPropertyValue('--clear')).toBe('96px');
});

test('a row of tools in the upper half of the window is not under a message', () => {
  const box = shown(<div role="toolbar" />, () => screen.getByRole('toolbar'), window.innerHeight - 20);
  expect(box.style.getPropertyValue('--clear')).toBe('0px');
});

test('a bar that is drawn only after the message came is cleared too', async () => {
  render(<Toasts />);
  act(() => toast('Saved.'));
  const box = screen.getByRole('status', { hidden: true });
  const bar = document.body.appendChild(document.createElement('div'));
  bar.setAttribute('role', 'toolbar');
  bar.getBoundingClientRect = () => ({ top: window.innerHeight - 96, height: 40 }) as DOMRect;
  await vi.waitFor(() => expect(box.style.getPropertyValue('--clear')).toBe('96px'));
  bar.remove();
  await vi.waitFor(() => expect(box.style.getPropertyValue('--clear')).toBe('0px'));
});

test('the message is told where the sheet on top begins: one that opens after it, and again when it has risen', async () => {
  render(<Toasts />);
  act(() => toast('Saved.'));
  const box = screen.getByRole('status', { hidden: true });
  const dialog = document.body.appendChild(document.createElement('dialog'));
  let top = 516;
  dialog.appendChild(document.createElement('div')).getBoundingClientRect = () => ({ top }) as DOMRect;
  await new Promise((done) => setTimeout(done, 50));          // the frame after it was drawn closed is over
  dialog.setAttribute('open', '');
  await vi.waitFor(() => expect(box.style.getPropertyValue('--sheet-top')).toBe('516px'));
  top = 500;
  dialog.firstElementChild!.dispatchEvent(new Event('animationend', { bubbles: true }));
  await vi.waitFor(() => expect(box.style.getPropertyValue('--sheet-top')).toBe('500px'));
  dialog.remove();
  await vi.waitFor(() => expect(box.style.getPropertyValue('--sheet-top')).toBe('0px'));
});

test('a sheet that opens after the message goes below it: what is shown last lies on top, and the glass of a sheet lets through what is under it', async () => {
  const shows = vi.fn();
  const proto = HTMLElement.prototype as { showPopover?: () => void };
  const real = proto.showPopover;
  proto.showPopover = shows;
  try {
    render(<Toasts />);
    const box = screen.getByRole('status', { hidden: true });
    box.matches = () => false;
    act(() => toast('Saved.'));
    expect(shows).toHaveBeenCalledTimes(1);
    const dialog = document.body.appendChild(document.createElement('dialog'));
    dialog.setAttribute('open', '');
    await vi.waitFor(() => expect(shows).toHaveBeenCalledTimes(2));
    dialog.appendChild(document.createElement('div'));          // it only changes: the message is not shown anew
    await new Promise((done) => setTimeout(done, 50));
    expect(shows).toHaveBeenCalledTimes(2);
    dialog.remove();
  } finally {
    proto.showPopover = real;
  }
});

test('the message follows a sheet that an iPhone keyboard moves up: only the visual viewport says so', async () => {
  const seen = new EventTarget();
  vi.stubGlobal('visualViewport', seen);
  render(<Toasts />);
  act(() => toast('Saved.'));
  const box = screen.getByRole('status', { hidden: true });
  const dialog = document.body.appendChild(document.createElement('dialog'));
  let top = 621;
  dialog.appendChild(document.createElement('div')).getBoundingClientRect = () => ({ top }) as DOMRect;
  dialog.setAttribute('open', '');
  await vi.waitFor(() => expect(box.style.getPropertyValue('--sheet-top')).toBe('621px'));
  top = 249;
  seen.dispatchEvent(new Event('resize'));
  await vi.waitFor(() => expect(box.style.getPropertyValue('--sheet-top')).toBe('249px'));
  dialog.remove();
  vi.unstubAllGlobals();
});

test('while a message is shown a sheet makes room for it below the top, and takes it back afterwards', () => {
  render(<Toasts />);
  act(() => toast('Saved.'));
  expect(document.documentElement.style.getPropertyValue('--said')).toBe('8px');
  act(() => toasts.set([]));
  expect(document.documentElement.style.getPropertyValue('--said')).toBe('');
});
