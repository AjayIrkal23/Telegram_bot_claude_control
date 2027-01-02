import { act as settle, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { forgetTyped } from './commands/commands.ts';
import { FakeEmulator, useFakes } from './testing/fakes.ts';
import { agent, APPLE, emulator, flush, open, PHONE, wire } from './testing/pane.tsx';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); forgetTyped(); agent(PHONE); });
afterEach(() => { agent(); vi.unstubAllGlobals(); });

const field = () => screen.getByLabelText('Command for build') as HTMLTextAreaElement;

it('sends a whole line and Enter, and keeps it for the list of the last ones', async () => {
  await open();
  expect(screen.getByRole('toolbar', { name: 'Line and keys' }).contains(field())).toBe(true);     // the foot of the pane: a short message stands above it
  fireEvent.change(field(), { target: { value: 'git status' } });
  expect(wire().keys).toBe('');
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(wire().keys).toBe('\x1b[200~git status\x1b[201~\r');
  expect(field().value).toBe('');
  fireEvent.keyDown(field(), { key: 'Enter' });
  expect(wire().keys.endsWith('\x1b[201~\r\r')).toBe(true);                // an empty line is Enter alone
  fireEvent.click(screen.getByRole('button', { name: 'Saved commands' }));
  expect(await screen.findByText('git status')).toBeTruthy();
});

it('gives the line the height that its words need, also after the phone was turned', async () => {
  await open();
  let needs = 44;
  Object.defineProperty(field(), 'scrollHeight', { get: () => needs });
  fireEvent.change(field(), { target: { value: 'docker compose up -d --build && docker compose logs -f' } });
  expect(field().style.height).toBe('44px');
  needs = 88;
  fireEvent(window, new Event('resize'));
  expect(field().style.height).toBe('88px');
});

it('does not keep a password among the last ones', async () => {
  await open();
  await settle(async () => wire().print('[sudo] password for mercy: '));
  fireEvent.change(field(), { target: { value: 'geheim' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  fireEvent.click(screen.getByRole('button', { name: 'Saved commands' }));
  await screen.findByText(/No commands saved/);
  expect(screen.queryByText('geheim')).toBeNull();
});

it('gives an iPhone its plain quotes back, on view before he sends', async () => {
  agent(APPLE);
  await open();
  fireEvent.change(field(), { target: { value: 'echo “a” — ‘b’' } });
  expect(field().value).toBe('echo "a" -- \'b\'');
  agent(PHONE);
  fireEvent.change(field(), { target: { value: 'echo “a”' } });
  expect(field().value).toBe('echo “a”');
});

it('writes key by key what its keyboard made of a word', async () => {
  await open();
  fireEvent.click(screen.getByRole('button', { name: 'Type key by key' }));
  const keys = screen.getByLabelText('Keyboard of mercy') as HTMLTextAreaElement;
  const type = (value: string) => { keys.value = value; fireEvent.input(keys); };
  fireEvent.compositionStart(keys);
  type(' t'); type(' te'); type(' teh'); type(' the');
  fireEvent.compositionEnd(keys);
  await flush();
  expect(wire().keys).toBe('teh\x7f\x7fhe');
  expect(keys.value).toBe(' ');
  type('');
  expect(wire().keys.at(-1)).toBe('\x7f');                                 // Backspace on nothing
  type(' \n');
  expect(wire().keys.at(-1)).toBe('\r');
  fireEvent.keyDown(keys, { key: 'Tab', shiftKey: true });
  fireEvent.keyDown(keys, { key: 'c', ctrlKey: true });
  expect(wire().keys.endsWith('\x1b[Z\x03')).toBe(true);
});

it('holds Ctrl for one key, or until it is tapped again', async () => {
  await open();
  const ctrl = screen.getByRole('button', { name: 'Control for the next key' });
  fireEvent.click(ctrl);
  fireEvent.change(field(), { target: { value: 'c' } });
  expect([wire().keys, field().value, ctrl.getAttribute('aria-pressed')]).toEqual(['\x03', '', 'false']);
  fireEvent.click(ctrl);
  fireEvent.click(ctrl);
  fireEvent.change(field(), { target: { value: 'a' } });
  fireEvent.change(field(), { target: { value: 'k' } });
  expect(wire().keys).toBe('\x03\x01\x0b');
  expect(ctrl.getAttribute('data-latched')).toBe('locked');
  fireEvent.click(ctrl);
  fireEvent.change(field(), { target: { value: 'x' } });
  expect(field().value).toBe('x');
});

it('shows first the eight keys that he needs most, and where the row goes on', async () => {
  const { container } = await open();
  const row = screen.getByRole('toolbar', { name: 'Keys' });
  expect([...row.querySelectorAll('button')].slice(0, 8).map((key) => key.textContent)).toEqual(['esc', 'tab', 'ctrl', 'alt', '←', '↓', '↑', '→']);
  const marks = () => [...container.querySelectorAll('i')].map((mark) => mark.hasAttribute('data-on'));
  expect(marks()).toEqual([true, false, false]);
  Object.defineProperties(row, { scrollWidth: { value: 1200 }, clientWidth: { value: 400 }, scrollLeft: { value: 800 } });
  fireEvent.scroll(row);
  expect(marks()).toEqual([false, false, true]);
});

it('has the keys that its keyboard lacks', async () => {
  await open();
  for (const name of ['Escape', 'Shift and Tab', 'New line without sending', 'Pipe']) fireEvent.click(screen.getByRole('button', { name }));
  fireEvent.pointerDown(screen.getByRole('button', { name: 'Up' }));
  fireEvent.pointerUp(screen.getByRole('button', { name: 'Up' }));
  expect(wire().keys).toBe('\x1b\x1b[Z\x1b\r|\x1b[A');
  fireEvent.change(field(), { target: { value: 'cd CO' } });
  fireEvent.click(screen.getByRole('button', { name: 'Tab' }));
  expect([wire().keys.slice(-6), field().value]).toEqual(['cd CO\t', '']);  // the shell completes what it has
});

it('puts a sign of the row where the cursor stands in his line, and sends the line before a key that needs it', async () => {
  await open();
  const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
  fireEvent.change(field(), { target: { value: 'cat a.txt  wc' } });
  field().setSelectionRange(10, 10);
  press('Pipe');
  expect([field().value, field().selectionStart, wire().keys]).toEqual(['cat a.txt | wc', 11, '']);
  press('Alt for the next key');
  press('Pipe');                                                           // with Alt it is a key again
  expect([field().value, wire().keys]).toEqual(['cat a.txt | wc', '\x1b|']);
  press('New line without sending');
  expect([field().value, wire().keys]).toEqual(['', '\x1b|cat a.txt | wc\x1b\r']);
});

it('sends no control characters with his line: a copied text can hide keys', async () => {
  await open();
  fireEvent.change(field(), { target: { value: 'ls\x03\x15 -la\x1b[201~' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(wire().keys).toBe('\x1b[200~ls -la[201~\x1b[201~\r');
});

it('leaves his words in the line when they did not go', async () => {
  await open();
  fireEvent.change(field(), { target: { value: 'git push' } });
  wire().readyState = WebSocket.CLOSING;                                    // the page does not know it yet
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('Not sent: mercy does not answer.')).toBeTruthy();
  expect([field().value, wire().keys]).toEqual(['git push', '']);
  fireEvent.click(screen.getByRole('button', { name: 'Tab' }));
  expect(field().value).toBe('git push');
});

it('asks before several lines that a keyboard writes from its own clipboard, key by key too', async () => {
  await open();
  fireEvent.click(screen.getByRole('button', { name: 'Type key by key' }));
  const keys = screen.getByLabelText('Keyboard of mercy') as HTMLTextAreaElement;
  keys.value = ' cd /tmp\nrm -r build\n';
  fireEvent.input(keys);
  expect(await screen.findByText(/^Paste \d lines into build\?$/)).toBeTruthy();
  expect([wire().keys, keys.value]).toEqual(['', ' ']);
});

it('takes the line and the keys away from one that has ended, and gives the bars of the app back', async () => {
  const { container } = await open();
  const covers = () => container.querySelector('[data-covers]') !== null;
  fireEvent.focus(field());
  expect(covers()).toBe(true);
  await settle(async () => wire().say({ t: 'exit', status: 1 }));
  expect(screen.getByText(/It has ended with 1/)).toBeTruthy();
  expect([screen.queryByLabelText('Command for build'), screen.queryByRole('toolbar', { name: 'Keys' }), screen.queryByLabelText('Keyboard of mercy')]).toEqual([null, null, null]);
  expect(covers()).toBe(false);
});

it('leaves the cursor in the line when he taps a button of the bar, or the keyboard closes and the tap hits nothing', async () => {
  await open();
  const takes = (name: string) => fireEvent.mouseDown(screen.getByRole('button', { name }));      // false: the press may not move the cursor
  expect([takes('History'), takes('More')]).toEqual([true, true]);
  fireEvent.focus(field());
  expect([takes('History'), takes('More'), fireEvent.mouseDown(screen.getByText('build'))]).toEqual([false, false, true]);
});

it('opens the history when he swipes down, and types nothing with it', async () => {
  await open({ acts: { 'term.history': { text: 'eins\nzwei' } } });
  await settle(async () => emulator().need.on.back());
  expect(await screen.findByText('zwei')).toBeTruthy();
  expect(wire().keys).toBe('');
});
