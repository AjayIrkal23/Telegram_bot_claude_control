import { act as settle, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { forgetTyped, remember } from './commands/commands.ts';
import { FakeEmulator, useFakes } from './testing/fakes.ts';
import { emulator, open, wire } from './testing/pane.tsx';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
// What a browser does and jsdom does not: a dialog that closes gives the focus back to what had it when it opened.
beforeEach(() => {
  useFakes();
  forgetTyped();
  const had = new WeakMap<HTMLDialogElement, HTMLElement>();
  vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(function show(this: HTMLDialogElement) { had.set(this, document.activeElement as HTMLElement); this.setAttribute('open', ''); });
  vi.spyOn(HTMLDialogElement.prototype, 'close').mockImplementation(function close(this: HTMLDialogElement) { this.removeAttribute('open'); had.get(this)?.focus(); });
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const button = (name: string) => screen.getByRole('button', { name });
/** `keys`: the button has the focus, as after Tab and Enter; else it is pressed and has none, as with a mouse in Safari. */
const press = (name: string, keys: boolean) => settle(async () => { if (keys) button(name).focus(); fireEvent.click(button(name)); });
/** As Escape closes it. */
const close = () => settle(async () => { fireEvent(screen.getByRole('dialog'), new Event('cancel', { cancelable: true })); });

it.each(['Commands', 'More'])('leaves the keyboard on "%s" when its sheet was closed with the keyboard, and takes it itself after the mouse', async (name) => {
  await open({ props: { focused: true } });
  const taken = emulator().focused;
  await press(name, true);
  await close();
  expect([document.activeElement === button(name), emulator().focused]).toEqual([true, taken]);
  (document.activeElement as HTMLElement).blur();
  await press(name, false);
  await close();
  expect(emulator().focused).toBe(taken + 1);
});

// Chrome gives a clicked button the keyboard and shows no ring on it; an Escape after that draws one. jsdom shows it on whatever has the focus.
it.each(['Commands', 'More'])('takes the keyboard itself when "%s" was opened with the mouse and closed with Escape', async (name) => {
  let ring = false;
  const matches = Element.prototype.matches;
  vi.spyOn(Element.prototype, 'matches').mockImplementation(function ringless(this: Element, selector: string) {
    return (ring || !selector.includes(':focus-visible')) && matches.call(this, selector);
  });
  await open({ props: { focused: true } });
  const taken = emulator().focused;
  await press(name, true);
  ring = true;
  await close();
  expect(emulator().focused).toBe(taken + 1);
});

it('gives the terminal the keyboard when he runs a command from the sheet', async () => {
  remember('mercy', 'ls');
  await open({ props: { focused: true } });
  const taken = emulator().focused;
  await press('Commands', true);
  fireEvent.click(await screen.findByText('ls'));
  await settle(async () => { fireEvent.click(screen.getByText('ls')); });
  expect([wire().keys.includes('ls'), emulator().focused]).toEqual([true, taken + 1]);
});
