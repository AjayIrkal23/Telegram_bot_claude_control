import { act as settle, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FakeEmulator, FakeWire, row, useFakes } from '../terminal/testing/fakes.ts';
import { PROJECT } from './testing/disk.ts';
import { agent, openPage, PHONE, useLayout } from './testing/page.tsx';
import { closeDesks } from './work/desk.ts';

/** A phone that lies on its side: a terminal takes the whole window there, over the bars of the editor too. */
vi.mock('../terminal/emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));

const looks = new Set<() => void>();
const own = [window.innerWidth, window.innerHeight];
const turn = (width: number, height: number) => settle(async () => {
  useLayout(width);
  Object.assign(window, { innerWidth: width, innerHeight: height });
  window.dispatchEvent(new Event('resize'));
  looks.forEach((look) => look());
});
beforeEach(async () => {
  vi.stubGlobal('ResizeObserver', class {
    look: () => void;
    constructor(look: () => void) { this.look = look; }
    observe() { looks.add(this.look); }
    unobserve() {}
    disconnect() { looks.delete(this.look); }
  });
  vi.stubGlobal('screen', { width: 390, height: 844 });
  useFakes();
  agent(PHONE);
});
afterEach(() => { closeDesks(); agent(); looks.clear(); Object.assign(window, { innerWidth: own[0], innerHeight: own[1] }); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const click = (target: Element) => settle(async () => { fireEvent.click(target); });
const open = (rows = [row('t1', { title: 'build', folder: `${PROJECT.root}/src` })]) => openPage({ topics: { terms: { rows } }, acts: { 'term.attach': { ticket: 'T' } } });
const stands = (what: string) => document.querySelector(what)?.closest('[hidden]') === null;
const textStands = () => stands('.cm-content');
const terminalStands = () => stands('[role="application"]');

it('the terminal has a way back to the text', async () => {
  await turn(844, 390);
  await open();
  await click(screen.getByRole('button', { name: 'Terminal, Ctrl `' }));
  await waitFor(() => expect(terminalStands()).toBe(true));
  expect(textStands()).toBe(false);
  await click(screen.getByRole('button', { name: /^Back/ }));
  expect([textStands(), terminalStands()]).toEqual([true, false]);
});

it('turned with the terminal in front, he still has the terminal, and upright it has no second way back', async () => {
  await turn(390, 844);
  await open();
  await click(screen.getByRole('tab', { name: 'Terminal' }));
  await waitFor(() => expect(FakeWire.all).toHaveLength(1));
  expect(screen.queryByRole('button', { name: /^Back/ })).toBeNull();
  await turn(844, 390);
  expect([textStands(), terminalStands()]).toEqual([false, true]);
  expect(FakeWire.all).toHaveLength(1);
  await turn(390, 844);
  expect(screen.getByRole('tab', { name: 'Terminal' }).getAttribute('aria-selected')).toBe('true');
});

it('a tablet that is turned with the sheet of the project open does not show the same files twice', async () => {
  vi.stubGlobal('screen', { width: 820, height: 1180 });
  await turn(820, 1180);
  await open();
  await click(screen.getByRole('button', { name: 'Files, search and changes' }));
  expect(screen.getAllByRole('tree')).toHaveLength(1);
  await turn(1180, 820);
  await waitFor(() => expect(screen.getAllByRole('tree')).toHaveLength(1));
  expect(screen.queryByRole('dialog')).toBeNull();
});

it('a tablet that is low only while its keyboard is open keeps both', async () => {
  vi.stubGlobal('screen', { width: 820, height: 1180 });
  await turn(1180, 820);
  const view = await open();
  await settle(async () => { view.desk.set({ terminal: true }); });
  await waitFor(() => expect(FakeWire.all).toHaveLength(1));
  await turn(1180, 420);
  expect([textStands(), terminalStands()]).toEqual([true, true]);
});
