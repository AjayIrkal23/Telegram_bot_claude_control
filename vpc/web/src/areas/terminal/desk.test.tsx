import { act as settle, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { askedText, holdToConfirm, renderApp, renderArea, typePin, type RenderAreaOptions } from '../../core/testing.tsx';
import { currentPath } from '../../core/state/nav.ts';
import { front, neighbour, readDesk } from './desk/desk.ts';
import { Edge } from './desk/Edge.tsx';
import area from './index.tsx';
import { answers, FakeEmulator, FakeWire, row, useFakes } from './testing/fakes.ts';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));

let width = 1440;
beforeEach(() => {
  useFakes();
  width = 1440;
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width);
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const ROWS = [row('t1', { title: 'build', command: 'node' }), row('t2', { title: 'notes' }), row('t3', { title: 'journal', root: true, folder: '/var/log', command: 'journalctl' })];
async function open(path: string[] = ['mercy', 'terminal'], options: RenderAreaOptions = {}) {
  const view = renderApp(path, { areas: [area], topics: { terms: { rows: ROWS }, claude: { rows: [{ key: '0123456789', label: 'rokotoko', folder: '/x', dead: false }] } }, act: answers(), ...options });
  await screen.findAllByRole(width >= 960 ? 'tab' : 'button', {}, { timeout: 5000 });
  await settle(async () => { await new Promise((done) => { setTimeout(done, 0); }); });
  return view;
}
const tab = (name: RegExp) => screen.getByRole('tab', { name });
const front_ = () => screen.getAllByRole('tab').find((one) => one.getAttribute('aria-selected') === 'true')?.textContent;
const tickets = (view: Awaited<ReturnType<typeof open>>) => view.link.ran.filter(({ id }) => /attach$/.test(id)).map(({ args }) => args.id);
const answerAll = () => settle(async () => FakeWire.all.forEach((wire) => { if (wire.readyState === 1 && wire.sent.length === 1) wire.say({ t: 'ok', id: 'x', title: 'x', root: false }); }));

describe('the tabs of a computer', () => {
  it('has one for each terminal, and switches without a new connection', async () => {
    const view = await open();
    expect(screen.getAllByRole('tab').map((one) => one.textContent)).toEqual(['build, running', 'notes', 'journalroot, running']);
    expect(front_()).toContain('journal');                                   // the newest, the first time
    fireEvent.click(tab(/notes/));
    await waitFor(() => expect(tickets(view)).toEqual(['t3', 't2']));
    await answerAll();
    fireEvent.click(tab(/journal/));
    fireEvent.click(tab(/notes/));
    await answerAll();
    expect(tickets(view)).toEqual(['t3', 't2']);
    expect(front_()).toContain('notes');
  });

  it('gives the keyboard back to the terminal in front when he chooses it once more', async () => {
    await open();
    await waitFor(() => expect(FakeEmulator.all.at(-1)?.focused).toBeGreaterThan(0));
    const emulator = FakeEmulator.all.at(-1)!;
    const before = emulator.focused;
    fireEvent.click(tab(/journal/));
    await waitFor(() => expect(emulator.focused).toBe(before + 1));
  });

  it('shows one of root that he has just opened before the list knows it, and asks the right service for it', async () => {
    const view = await open();
    fireEvent.click(screen.getByRole('button', { name: 'New terminal' }));
    fireEvent.click(await screen.findByRole('tab', { name: 'As root' }));
    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    await holdToConfirm();
    await typePin();
    await waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'term.root.attach', args: { id: 'tffffffff' } }));
    expect(front_()).toContain('…');
    await settle(async () => view.link.tell('terms', { rows: [...ROWS, row('tffffffff', { title: 'mercy', root: true })] }));
    expect(front_()).toContain('mercy');
    expect(tickets(view)).toEqual(['t3', 'tffffffff']);
  });

  it('marks what has printed something since he looked', async () => {
    await open(['mercy', 'terminal', 't1']);
    fireEvent.click(tab(/notes/));
    await waitFor(() => expect(FakeWire.all).toHaveLength(2));
    await answerAll();
    expect(screen.queryByRole('img', { name: 'Something new' })).toBeNull();
    await settle(async () => FakeWire.all[0].print('done'));
    expect(within(tab(/build/)).getByRole('img', { name: 'Something new' })).toBeTruthy();
    expect(FakeWire.all[0].sent.filter((one) => one.t === 'ack')).toEqual([]);         // and nothing more is drawn for it
    fireEvent.click(tab(/build/));
    expect(screen.queryByRole('img', { name: 'Something new' })).toBeNull();
  });

  it('goes round with the keys, and comes back as he left it', async () => {
    await open(['mercy', 'terminal', 't1']);
    const key = (code: string) => settle(async () => { FakeEmulator.all.at(-1)!.key({ ctrlKey: true, shiftKey: true, code }); });
    await key('ArrowRight');
    expect(front_()).toContain('notes');
    await key('ArrowLeft');
    await key('ArrowLeft');
    expect(front_()).toContain('journal');
    await key('KeyE');
    fireEvent.click(within(document.querySelector<HTMLElement>('[class*=chooser]')!).getByText('notes'));
    fireEvent.click(screen.getByRole('button', { name: 'One above the other' }));
    cleanup();
    await open();
    expect(front_()).toContain('journal');
    expect(readDesk('mercy').split).toMatchObject({ way: 'below', other: { pc: 'mercy', id: 't2' } });
    expect(screen.getAllByRole('application')).toHaveLength(2);
  });

  it('shows a session of Claude beside the terminals', async () => {
    await open(['mercy', 'terminal', 'c0123456789']);
    expect(front_()).toContain('rokotoko');
    fireEvent.click(tab(/notes/));
    expect(tab(/rokotoko/)).toBeTruthy();
  });

  it('goes to the next one when one is closed', async () => {
    const view = await open(['mercy', 'terminal', 't2']);
    await answerAll();
    await settle(async () => FakeWire.all[0].say({ t: 'exit', status: 0 }));
    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(front_()).toContain('build');
    await settle(async () => view.link.tell('terms', { rows: ROWS.filter(({ id }) => id !== 't2') }));
    expect(screen.queryByRole('tab', { name: /notes/ })).toBeNull();
  });
});

describe('two at once', () => {
  it('takes one of the other PC, with its own connection and its own colours', async () => {
    const view = await open(['mercy', 'terminal', 't1']);
    fireEvent.click(screen.getByRole('button', { name: 'Split' }));
    const chooser = within(document.querySelector<HTMLElement>('[class*=chooser]')!);
    expect(chooser.queryByText('build')).toBeNull();                         // it stands there already
    fireEvent.click(chooser.getByRole('tab', { name: 'girni' }));
    fireEvent.click(await chooser.findByText('build'));
    await waitFor(() => expect(view.links.girni.ran.at(-1)).toMatchObject({ id: 'term.attach', args: { id: 't1' } }));
    await waitFor(() => expect(FakeWire.all.map(({ url }) => new URL(url).host)).toEqual(['pc.docketrun.in', 'pc-girni.docketrun.in']));
    expect([...document.querySelectorAll('[role=application]')].map((one) => one.closest('[data-pc]')!.getAttribute('data-pc'))).toEqual(['mercy', 'girni']);
    fireEvent.click(screen.getByRole('button', { name: 'Split' }));
    expect(screen.getAllByRole('application')).toHaveLength(1);
  });

  it('has an edge that is dragged and stays between its ends', () => {
    const move = vi.fn();
    const { getByRole } = renderArea(<div><Edge way="beside" part={0.5} onMove={move} /></div>);
    const edge = getByRole('separator');
    vi.spyOn(edge.parentElement!, 'getBoundingClientRect').mockReturnValue({ left: 100, top: 0, width: 1000, height: 500 } as DOMRect);
    fireEvent.pointerMove(edge, { clientX: 400 });
    expect(move).not.toHaveBeenCalled();
    fireEvent.pointerDown(edge, { clientX: 600 });
    fireEvent.pointerMove(edge, { clientX: 400 });
    fireEvent.pointerMove(edge, { clientX: 5 });
    fireEvent.pointerUp(edge);
    fireEvent.keyDown(edge, { key: 'ArrowRight' });
    fireEvent.pointerMove(edge, { clientX: 700 });
    expect(move.mock.calls.flat().map((part) => Math.round(part * 100))).toEqual([30, 20, 55]);
  });

  it('stays where he has put it, also with the arrow keys', async () => {
    await open(['mercy', 'terminal', 't1']);
    fireEvent.click(screen.getByRole('button', { name: 'Split' }));
    for (let i = 0; i < 3; i += 1) fireEvent.keyDown(screen.getByRole('separator'), { key: 'ArrowRight' });
    expect(readDesk('mercy').split!.part).toBeCloseTo(0.65);
  });
});

describe('the list of a phone', () => {
  beforeEach(() => { width = 390; });

  it('shows what runs where, and opens one', async () => {
    await open();
    expect(await screen.findByText('node · ~/CODE_FILES/face_detect · opened 12 min ago')).toBeTruthy();
    expect(screen.getByText('journalctl · /var/log · opened 12 min ago')).toBeTruthy();
    fireEvent.click(screen.getByText('notes'));
    expect(currentPath()).toEqual(['mercy', 'terminal', 't2']);
    fireEvent.click(await screen.findByRole('button', { name: 'Back' }));
    expect(currentPath()).toEqual(['mercy', 'terminal']);
  });

  it('opens a new one in a folder that he looks for, as himself or as root', async () => {
    const view = await open();
    fireEvent.click(await screen.findByRole('button', { name: 'New terminal' }));
    fireEvent.change(await screen.findByLabelText('Folder'), { target: { value: 'roko' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Open in rokotoko' }));
    await waitFor(() => expect(currentPath()).toEqual(['mercy', 'terminal', 'tffffffff']));
    expect(view.link.ran.find(({ id }) => id === 'term.new')!.args).toEqual({ folder: '/home/mercy/CODE_FILES/rokotoko', cols: 80, rows: 24 });
    cleanup();
    const again = await open();
    fireEvent.click(await screen.findByRole('button', { name: 'As root' }));
    fireEvent.change(await screen.findByLabelText('Folder'), { target: { value: '/var/log' } });
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'logs' } });
    fireEvent.click(screen.getByRole('button', { name: 'Open in log' }));
    await holdToConfirm();
    await typePin();
    await waitFor(() => expect(again.link.ran.find(({ id }) => id === 'term.root.new')).toMatchObject({ signed: true, args: { folder: '/var/log', title: 'logs' } }));
  });

  it('joins a root terminal that runs without a question', async () => {
    const view = await open(['mercy', 'terminal', 't3']);
    await waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'term.root.attach', args: { id: 't3' } }));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('is asked once for each new root terminal, however often he presses Enter', async () => {
    const view = await open();
    const made = () => view.link.ran.filter(({ id }) => id === 'term.root.new').length;
    fireEvent.click(await screen.findByRole('button', { name: 'As root' }));
    const folder = await screen.findByLabelText<HTMLInputElement>('Folder');
    fireEvent.change(folder, { target: { value: '/var/log' } });
    fireEvent.submit(folder.form!);
    fireEvent.submit(folder.form!);
    fireEvent.click(screen.getByRole('button', { name: 'Open in log' }));
    expect(await askedText()).toBe('Open a new root terminal on mercy? It can do anything there.');
    expect(screen.getAllByRole('button', { name: /^Hold to/ })).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Hold to/ })).toBeNull());
    expect([made(), folder.value]).toEqual([0, '/var/log']);                 // he said no: the sheet is still there with what he typed
    fireEvent.submit(folder.form!);
    await holdToConfirm();
    await typePin();
    await waitFor(() => expect(currentPath()).toEqual(['mercy', 'terminal', 'tffffffff']));
    expect(made()).toBe(1);
  });

  it('offers the folders of last time when nothing is open, as after a restart', async () => {
    const view = await open(undefined, { topics: { terms: { rows: [] } } });
    expect(await screen.findByText('No terminal open on mercy.')).toBeTruthy();
    fireEvent.click(await screen.findByText('/etc'));
    await waitFor(() => expect(view.link.ran.find(({ id }) => id === 'term.new')!.args.folder).toBe('/etc'));
  });

  it('speaks of PowerShell and administrators on Windows', async () => {
    await open(undefined, { system: 'windows', topics: { terms: { rows: [row('t1', { title: 'x', root: true, command: 'pwsh' })] } } });
    expect(await screen.findByRole('button', { name: 'New PowerShell' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'As administrator' })).toBeTruthy();
    expect(document.querySelector('main')!.textContent).not.toMatch(/Terminal|As root|\broot\b/);
  });

  it('has no button for what this PC does not have', async () => {
    const view = await open();
    const actions = new Map(view.link.get().actions);
    actions.delete('term.root.new');
    await settle(async () => view.link.set({ actions }));
    expect(screen.queryByRole('button', { name: 'As root' })).toBeNull();
  });
});

it('reads what is kept, whatever stands there', () => {
  for (const text of ['', 'nonsense', '5', '{"extra":[1,"rm"],"split":{"part":9,"other":{"pc":1}},"active":7}']) {
    localStorage.setItem('vpc-term:x', text);
    const desk = readDesk('x');
    expect([desk.active, desk.extra]).toEqual([null, []]);
    if (desk.split) expect(desk.split).toEqual({ way: 'beside', part: 0.5, other: null });
  }
  expect(neighbour(['a', 'b'], 'b', 1)).toBe('a');
  expect(neighbour([], 'b', 1)).toBeNull();
  expect(front([], [], 't9')).toBeNull();
});
