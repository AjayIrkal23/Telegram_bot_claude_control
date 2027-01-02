import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { Sheet } from '../kit/Sheet.tsx';
import { closeSearch, openSearch } from '../search/open.ts';
import { usePc } from '../state/hooks.ts';
import { currentPath, go, replace } from '../state/nav.ts';
import { useMeasure, useSize } from '../state/size.ts';
import { renderApp } from '../testing.tsx';
import type { AreaDef } from '../types/area.ts';

const [PHONE, TABLET, SIDEWAYS] = [390, 800, 1180];
let width = PHONE;
let under = 0;
const watchers = new Set<() => void>();

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class {
    run: () => void;
    constructor(run: () => void) { this.run = run; }
    observe() { watchers.add(this.run); }
    disconnect() { watchers.delete(this.run); }
  });
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockImplementation(() => width);
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(() => under);
});
afterEach(() => { replace([]); watchers.clear(); vi.unstubAllGlobals(); vi.restoreAllMocks(); under = 0; });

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

async function write(): Promise<HTMLInputElement> {
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Write to mercy' })); });
  const field = screen.getByLabelText<HTMLInputElement>('Text for mercy');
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
  await turn(PHONE);
  stillThere(field);
  expect(currentPath()).toEqual(['mercy', 'settings', 'claude']);
  await turn(SIDEWAYS);
  stillThere(field);
});

test('a page beside the list that he never touched makes room for the list', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'settings'], { areas });
  await turn(TABLET);
  expect(screen.getByRole('button', { name: 'Write to mercy' })).toBeTruthy();
  expect(screen.getByRole('button', { name: /power/ })).toBeTruthy();
  await turn(PHONE);
  expect(screen.queryByRole('button', { name: 'Write to mercy' })).toBeNull();
  expect(screen.getByRole('button', { name: /power/ })).toBeTruthy();
  expect(currentPath()).toEqual(['mercy', 'settings']);
});

test('what he used on a page that he had chosen does not count for the list that he goes back to', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'settings', 'power'], { areas });
  await write();
  await act(async () => { go(['mercy', 'settings']); });
  await turn(PHONE);
  expect(currentPath()).toEqual(['mercy', 'settings']);
  expect(screen.queryByRole('button', { name: 'Write to mercy' })).toBeNull();
});

test('a fault on Home, in the search or in a line of an area stays there: the rest goes on, and it can be opened again', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  const stopped = () => screen.queryAllByText('This page stopped because of a fault in the app.');
  const wrong = { terms: { rows: [null] } };             // what a PC should never send
  const { links } = renderApp([], { areas, topics: wrong });
  expect(stopped()).toHaveLength(1);
  for (const link of Object.values(links)) link.tell('terms', { rows: [] });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Open it again' })); });
  expect(stopped()).toHaveLength(0);
  expect(screen.getAllByRole('button', { name: /^Screen of/ })).toHaveLength(2);
  cleanup();

  let broken = true;
  const Strip = () => { if (broken) throw new Error('strip'); return <p>2 files on their way</p>; };
  renderApp(['mercy', 'files'], { areas: [areas[0], { ...areas[1], Strip }] });
  expect(screen.getByRole('button', { name: 'Write to mercy' })).toBeTruthy();
  broken = false;
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Open it again' })); });
  expect(screen.getByText('2 files on their way')).toBeTruthy();
  cleanup();

  renderApp(['mercy', 'files'], { areas: [areas[0], { ...areas[1], search: [null] as unknown as AreaDef['search'] }] });
  await act(async () => openSearch());
  expect(stopped()).toHaveLength(1);
  expect(screen.getByRole('button', { name: 'Write to mercy' })).toBeTruthy();
  act(closeSearch);
  expect(stopped()).toHaveLength(0);
});

test('a page says after a second and a half that the PC does not answer, not before', async () => {
  vi.useFakeTimers();
  try {
    width = PHONE;
    const { links } = renderApp(['mercy', 'settings', 'power'], { areas });
    await act(async () => links.mercy.set({ state: 'offline', offlineSince: Date.now() }));
    await act(async () => { await vi.advanceTimersByTimeAsync(1400); });
    expect(screen.queryByText('Reconnecting…')).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(100); });
    expect(screen.getByText('Reconnecting…')).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

test('beside a page the list of the settings stays where he scrolled it, whichever row he chooses', async () => {
  width = SIDEWAYS;
  renderApp(['mercy', 'settings', 'claude'], { areas });
  const row = () => screen.getByRole('button', { name: /power/ });
  const list = row().closest('section')!.parentElement!.parentElement!.parentElement!.parentElement!;        // .scroll of kit/Screen
  list.scrollTop = 140;
  fireEvent.scroll(list);
  await act(async () => { fireEvent.click(row()); });
  expect(currentPath()).toEqual(['mercy', 'settings', 'power']);
  expect(list.isConnected).toBe(true);
  expect(list.scrollTop).toBe(140);
});

test('the size of the window is known before the first drawing, not a moment after it', async () => {
  width = PHONE;
  renderApp([]);                          // the size is that of a phone now
  cleanup();
  width = SIDEWAYS;
  let first = '';
  function Probe() {
    const box = useRef<HTMLDivElement>(null);
    const size = useSize();
    useMeasure(box, box);
    // Behind the drawing of React and before anything that waits for the browser to have drawn: what he would see.
    useLayoutEffect(() => { queueMicrotask(() => { first ||= box.current!.textContent!; }); }, []);
    return <div ref={box}>{size}</div>;
  }
  const env = globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean };
  env.IS_REACT_ACT_ENVIRONMENT = false;          // `act` would run every effect at once, whichever kind it is
  const root = createRoot(document.createElement('div'));
  try {
    root.render(<Probe />);
    await vi.waitFor(() => expect(first).not.toBe(''));
    expect(first).toBe('wide');
  } finally {
    root.unmount();
    env.IS_REACT_ACT_ENVIRONMENT = true;
  }
});

test('the app knows how much of a page its bars cover, so that the end of the page, and one that covers the window, leave room for them', async () => {
  width = SIDEWAYS;
  const { container } = renderApp(['mercy', 'overview'], { areas });
  const app = container.firstElementChild as HTMLElement;
  expect(app.style.getPropertyValue('--under')).toBe('0px');
  under = 60;
  await measured();
  expect(app.style.getPropertyValue('--under')).toBe('60px');
});
