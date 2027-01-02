// Away, locked or refused: what would go to the PC looks switched off, not only the key that sends.
import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { renderApp, renderArea } from '../../core/testing.tsx';
import area from './index.tsx';
import { List } from './list/List.tsx';
import { TerminalPane } from './pane.tsx';
import { answers, FakeEmulator, FakeWire, row, useFakes } from './testing/fakes.ts';
import { agent, flush, PHONE, wire } from './testing/pane.tsx';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); });
afterEach(() => { agent(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const keys = () => screen.getByRole('toolbar', { name: 'Line and keys' }).getAttribute('aria-disabled');
const pane = (acts: Record<string, unknown> = {}) =>
  renderArea(<TerminalPane pc="mercy" id="t11111111" />, { topics: { terms: { rows: [row('t11111111', { title: 'build' })] } }, act: answers(acts) });

it('switches the command line and the key row off while the PC is away or locked, and not while it first connects', async () => {
  agent(PHONE);
  const { link } = pane();
  await waitFor(() => expect(FakeWire.all.length).toBeGreaterThan(0));
  await flush();
  expect(keys()).toBeNull();
  await settle(async () => { wire().say({ t: 'ok', id: 't11111111', title: 'build', root: false }); });
  expect(keys()).toBeNull();
  await settle(async () => wire().breaks());
  expect(keys()).toBe('true');
  await settle(async () => link.set({ unlocked: false }));
  expect(keys()).toBe('true');
});

it('switches them off for a terminal that was refused', async () => {
  agent(PHONE);
  pane({ 'term.attach': () => { throw new VpcError('failed', 'No room for another view.'); } });
  await screen.findByRole('button', { name: 'Try again' });
  expect(keys()).toBe('true');
});

it('offers no new terminal in the list while the PC is away', async () => {
  const { link } = renderArea(<List rows={[]} error={null} again={() => {}} stale={false} onOpen={() => {}} onNew={() => {}} />, { act: answers() });
  const off = () => ['New terminal', 'As root'].map((name) => (screen.getByRole('button', { name }) as HTMLButtonElement).disabled);
  expect(off()).toEqual([false, false]);
  await settle(async () => link.set({ state: 'offline' }));
  expect(off()).toEqual([true, true]);
});

it('offers none on a computer either: the plus, the list and the chooser', async () => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => 1440);
  const { link } = renderApp(['mercy', 'terminal'], { areas: [area], topics: { terms: { rows: [row('t1')] } }, act: answers() });
  fireEvent.click(await screen.findByRole('button', { name: 'Split' }, { timeout: 5000 }));
  await flush();
  const off = () => screen.getAllByRole('button', { name: 'New terminal' }).map((one) => (one as HTMLButtonElement).disabled);
  expect(off().length).toBeGreaterThan(1);
  expect(off()).not.toContain(true);
  await settle(async () => link.set({ state: 'offline' }));
  expect(off()).not.toContain(false);
});
