import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { holdToConfirm, renderApp, typePin } from '../../core/testing.tsx';
import { back, currentPath } from '../../core/state/nav.ts';
import area from './index.tsx';
import { usualFont } from './lib/kept.ts';
import { answers, FakeEmulator, FakeWire, row, useFakes } from './testing/fakes.ts';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));

// A tablet that is turned, or a window made smaller: 820 px is no computer, 1180 px is one.
let width = 820;
const watchers = new Set<() => void>();
beforeEach(() => {
  useFakes();
  localStorage.clear();
  width = 820;
  watchers.clear();
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width);
  vi.stubGlobal('ResizeObserver', class { run: () => void; constructor(run: () => void) { this.run = run; } observe() { watchers.add(this.run); } disconnect() { watchers.delete(this.run); } unobserve() {} });
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const turn = (to: number) => settle(async () => { width = to; [...watchers].forEach((run) => run()); });

const ROWS = [row('t1', { title: 'build', command: 'node' }), row('t2', { title: 'notes' })];
async function open(path: string[]) {
  const view = renderApp(path, { areas: [area], topics: { terms: { rows: ROWS } }, act: answers() });
  await screen.findByRole(path[2] ? 'application' : 'button', path[2] ? {} : { name: 'New terminal' }, { timeout: 5000 });
  await settle(async () => { await new Promise((done) => { setTimeout(done, 0); }); });
  return view;
}
const more = async (what: string) => { fireEvent.click(screen.getAllByRole('button', { name: 'More' })[0]); fireEvent.click(await within(await screen.findByRole('dialog')).findByRole('button', { name: what })); };

it('takes the size of the letters from the look, until he chooses one', () => {
  document.documentElement.style.setProperty('--term-size', '0.75rem');
  expect([usualFont(true), usualFont(false)]).toEqual([12, 12]);
  document.documentElement.style.setProperty('--term-size', '90px');
  expect(usualFont(true)).toBe(24);
  document.documentElement.style.removeProperty('--term-size');
  expect([usualFont(true), usualFont(false)]).toEqual([13, 14]);
});

describe('the width crosses 960 px', () => {
  it('leaves an open sheet of a terminal with what he typed, and its connection', async () => {
    await open(['mercy', 'terminal', 't1']);
    await more('Paste');
    fireEvent.change(await screen.findByLabelText('Text to paste'), { target: { value: 'npm ci\nnpm test' } });
    for (const to of [1180, 820, 1180]) {
      await turn(to);
      expect(screen.getByLabelText<HTMLTextAreaElement>('Text to paste').value).toBe('npm ci\nnpm test');
    }
    expect(FakeWire.all).toHaveLength(1);
    expect(screen.getAllByRole('tab', { hidden: true }).map((one) => one.textContent)).toEqual(['build, running', 'notes']);
  });

  it('leaves the sheet for a new terminal, from the list and from the tabs', async () => {
    const view = await open(['mercy', 'terminal']);
    fireEvent.click(await screen.findByRole('button', { name: 'As root' }));
    fireEvent.change(await screen.findByLabelText('Folder'), { target: { value: '/var/log' } });
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'logs' } });
    await turn(1180);
    await turn(820);
    await turn(1180);
    expect([screen.getByLabelText<HTMLInputElement>('Folder').value, screen.getByLabelText<HTMLInputElement>('Name').value]).toEqual(['/var/log', 'logs']);
    fireEvent.click(screen.getByRole('button', { name: 'Open in log' }));
    await holdToConfirm();
    await typePin();
    await waitFor(() => expect(view.link.ran.find(({ id }) => id === 'term.root.new')).toMatchObject({ args: { folder: '/var/log', title: 'logs' } }));
  });

  it('keeps the terminal that he has in front, and Back is the list', async () => {
    await open(['mercy', 'terminal']);
    await turn(1180);
    fireEvent.click(await screen.findByRole('tab', { name: /build/ }));
    await turn(820);
    expect(screen.getByRole('application').getAttribute('aria-label')).toBe('build on mercy');
    expect(screen.queryAllByRole('tab')).toEqual([]);
    await settle(async () => back());
    expect(screen.queryByRole('application')).toBeNull();
    expect(await screen.findByText('notes')).toBeTruthy();
    fireEvent.click(screen.getByText('notes'));
    expect(currentPath()).toEqual(['mercy', 'terminal', 't2']);
    await turn(1180);
    await turn(820);
    fireEvent.click(await screen.findByRole('button', { name: 'Back to the list' }));
    expect(currentPath()).toEqual(['mercy', 'terminal']);
  });
});
