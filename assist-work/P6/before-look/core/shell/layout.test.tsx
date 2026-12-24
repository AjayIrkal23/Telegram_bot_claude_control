import { act, fireEvent, screen } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { Sheet } from '../kit/Sheet.tsx';
import { usePc } from '../state/hooks.ts';
import { currentPath, go, replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import type { AreaDef } from '../types/area.ts';

const [PHONE, TABLET, SIDEWAYS] = [390, 800, 1180];
let width = PHONE;
let foot = 0;
const watchers = new Set<() => void>();

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class {
    run: () => void;
    constructor(run: () => void) { this.run = run; }
    observe() { watchers.add(this.run); }
    disconnect() { watchers.delete(this.run); }
  });
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockImplementation(() => width);
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(() => foot);
});
afterEach(() => { replace([]); watchers.clear(); vi.unstubAllGlobals(); vi.restoreAllMocks(); foot = 0; });

const measured = () => act(async () => { watchers.forEach((run) => run()); });
const turn = (to: number) => { width = to; return measured(); };

/** A page with a sheet that he types into. */
function Note() {
  const { name } = usePc();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>Write to {name}</button>
      <Sheet open={open} onClose={() => setOpen(false)} title={`Note for ${name}`}><input aria-label={`Text for ${name}`} /></Sheet>
    </>
  );
}
const page = (id: string, tab: AreaDef['tab'], order: number): AreaDef => ({ id, tab, group: 'system', title: id, icon: () => null, order, Page: Note });
const areas = [page('overview', 'overview', 10), page('files', 'files', 20), page('claude', 'settings', 30), page('power', 'settings', 40)];

async function write(name = 'mercy'): Promise<HTMLInputElement> {
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: `Write to ${name}`, hidden: true })); });
  const field = screen.getByLabelText<HTMLInputElement>(`Text for ${name}`);
  fireEvent.input(field, { target: { value: 'half a sentence' } });
  return field;
}
function stillThere(field: HTMLInputElement): void {
  expect(field.isConnected).toBe(true);
  expect(field.value).toBe('half a sentence');
  expect(field.closest('dialog')?.open).toBe(true);
}

test.each([['overview'], ['files'], ['settings', 'power']])('a sheet on %s %s stays open with what he typed, however the window changes', async (...path) => {
  width = PHONE;
  renderApp(['mercy', ...path], { areas });
  const field = await write();
  for (const to of [TABLET, SIDEWAYS, TABLET, PHONE, SIDEWAYS]) {
    await turn(to);
    stillThere(field);
  }
  expect(currentPath()).toEqual(['mercy', ...path]);
});

test('the page that stands beside the list without a choice stays when he has used it, and is the page he is on', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'settings'], { areas });
  const field = await write();
  await turn(TABLET);
  stillThere(field);
  expect(currentPath()).toEqual(['mercy', 'settings', 'claude']);
  await turn(SIDEWAYS);
  stillThere(field);
});

test('a page beside the list that he never touched makes room for the list', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'settings'], { areas });
  expect(screen.getByRole('button', { name: 'Write to mercy' })).toBeTruthy();
  await turn(TABLET);
  expect(screen.queryByRole('button', { name: 'Write to mercy' })).toBeNull();
  expect(screen.getByRole('button', { name: /power/ })).toBeTruthy();
  expect(currentPath()).toEqual(['mercy', 'settings']);
});

test('what he used on a page that he had chosen does not count for the list that he goes back to', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'settings', 'power'], { areas });
  await write();
  await act(async () => { go(['mercy', 'settings']); });
  await turn(TABLET);
  expect(currentPath()).toEqual(['mercy', 'settings']);
  expect(screen.queryByRole('button', { name: 'Write to mercy' })).toBeNull();
});

test('with both PCs side by side the sheet of the second one stays too', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'overview'], { areas });
  await act(async () => { fireEvent.click(screen.getByRole('tab',{ name: 'Both' })); });
  const field = await write('girni');
  await turn(TABLET);
  stillThere(field);
  await turn(SIDEWAYS);
  await act(async () => { fireEvent.click(screen.getByRole('tab',{ name: 'mercy' })); });
});

test('the app knows how high the question at its foot is, so that a page that covers the window leaves room for it', async () => {
  width = SIDEWAYS;
  const { container } = renderApp(['mercy', 'overview'], { areas });
  const app = container.firstElementChild as HTMLElement;
  expect(app.style.getPropertyValue('--foot')).toBe('0px');
  foot = 60;
  await measured();
  expect(app.style.getPropertyValue('--foot')).toBe('60px');
});
