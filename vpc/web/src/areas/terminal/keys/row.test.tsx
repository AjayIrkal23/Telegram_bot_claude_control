import { act as settle, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { setPref } from '../../../core/index.ts';
import { FakeEmulator, useFakes } from '../testing/fakes.ts';
import { agent, open, PHONE, wire } from '../testing/pane.tsx';
import { MORE, USUAL } from './keys.ts';

vi.mock('../emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); agent(PHONE); });
afterEach(() => { agent(); vi.unstubAllGlobals(); });

/** What xterm sends, plain, with Ctrl, with Alt and with both. Written from its table and not from `typing.ts`. */
const same = (bytes: string) => [bytes, bytes, bytes, bytes];
const letter = (last: string, lead = '\x1b[') => [`${lead}${last}`, `\x1b[1;5${last}`, `\x1b[1;3${last}`, `\x1b[1;7${last}`];
const tilde = (n: number) => [`\x1b[${n}~`, `\x1b[${n};5~`, `\x1b[${n};3~`, `\x1b[${n};7~`];
const sign = (plain: string, ctrl = plain) => [plain, ctrl, `\x1b${plain}`, `\x1b${ctrl}`];
const BYTES: Record<string, string[]> = {
  Escape: same('\x1b'), Tab: ['\t', '\t', '\x1b\t', '\x1b\t'], 'Shift and Tab': same('\x1b[Z'), 'New line without sending': same('\x1b\r'),
  Left: letter('D'), Down: letter('B'), Up: letter('A'), Right: letter('C'), Home: letter('H'), End: letter('F'), 'Page up': tilde(5), 'Page down': tilde(6),
  Pipe: sign('|'), Slash: sign('/'), Tilde: sign('~'), Dash: sign('-'), Underscore: sign('_', '\x1f'), Star: sign('*'),
  'Control C, stop': sign('\x03'), 'Control D, end of input': sign('\x04'), 'Control Z, into the background': sign('\x1a'), 'Control L, clear': sign('\x0c'),
  'Control R, search in the shell': sign('\x12'), Delete: tilde(3), Insert: tilde(2),
  F1: letter('P', '\x1bO'), F2: letter('Q', '\x1bO'), F3: letter('R', '\x1bO'), F4: letter('S', '\x1bO'),
  ...Object.fromEntries([15, 17, 18, 19, 20, 21, 23, 24].map((n, i) => [`F${i + 5}`, tilde(n)])),
};

it('sends the bytes of every key of the row, plain and with Ctrl, Alt and both held', async () => {
  await open();
  await settle(async () => setPref('term.keys', { first: [...USUAL.first, ...MORE.map(({ id }) => id)], second: USUAL.second }));
  const tap = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
  const got: Record<string, string[]> = {};
  for (const name of Object.keys(BYTES)) {
    got[name] = [[], ['Control'], ['Alt'], ['Control', 'Alt']].map((held) => {
      held.forEach((one) => tap(`${one} for the next key`));
      wire().sent.length = 0;
      tap(name);
      return wire().keys;
    });
  }
  expect(got).toEqual(BYTES);
});
