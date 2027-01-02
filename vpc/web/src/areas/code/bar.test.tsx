import { act as settle, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FakeEmulator, FakeWire, row, useFakes } from '../terminal/testing/fakes.ts';
import { PROJECT } from './testing/disk.ts';
import { agent, openPage, press, useLayout } from './testing/page.tsx';
import { closeDesks } from './work/desk.ts';

vi.mock('../terminal/emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); useLayout(); });
afterEach(() => { closeDesks(); agent(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('a button of the terminal\'s bar that the keyboard reaches keeps it: the shell does not take it away', async () => {
  await openPage({ topics: { terms: { rows: [row('t1', { title: 'build', folder: PROJECT.root })] } }, acts: { 'term.attach': { ticket: 'T' } } });
  await press('`', { ctrlKey: true });
  await waitFor(() => expect(FakeWire.all).toHaveLength(1));
  await settle(async () => { FakeWire.all[0].say({ t: 'ok', id: 't1', title: 'build', root: false }); });
  await settle(async () => { screen.getByRole('button', { name: 'Files, search and changes' }).focus(); });     // the keyboard is up at the text
  const taken = FakeEmulator.all[0].focused;
  await settle(async () => { screen.getByRole('button', { name: 'Hide the Terminal' }).focus(); });
  expect(FakeEmulator.all[0].focused).toBe(taken);
});
