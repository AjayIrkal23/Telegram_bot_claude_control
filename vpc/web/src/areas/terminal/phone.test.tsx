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

it('opens the history when he swipes down, and types nothing with it', async () => {
  await open({ acts: { 'term.history': { text: 'eins\nzwei' } } });
  await settle(async () => emulator().need.on.back());
  expect(await screen.findByText('zwei')).toBeTruthy();
  expect(wire().keys).toBe('');
});
