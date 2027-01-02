import { act as settle, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import type { RenderAreaOptions } from '../../core/testing.tsx';
import { forgetTyped } from './commands/commands.ts';
import { saysOf } from './list/List.tsx';
import { FakeEmulator, FakeWire, row, useFakes } from './testing/fakes.ts';
import { emulator, open, state, wire } from './testing/pane.tsx';
import { askedText, sayYes } from '../../core/testing.tsx';

vi.mock('./emulator/emulator.ts', () => ({ createEmulator: async (need: any) => new FakeEmulator(need) }));
beforeEach(() => { useFakes(); forgetTyped(); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('one terminal', () => {
  it('shows what comes, sends what is typed, and says whose it is', async () => {
    const { link } = await open();
    expect(link.ran.at(-1)).toMatchObject({ id: 'term.attach', args: { id: 't11111111', cols: 80, rows: 24 } });
    expect([wire().url, wire().ticket]).toEqual(['wss://pc.docketrun.in/ws/term', 'T1']);
    await settle(async () => wire().print('mercy$ ä你'));
    expect(emulator().text).toBe('mercy$ ä你');
    emulator().need.on.data(new TextEncoder().encode('ls\r'));
    expect(wire().keys).toBe('ls\r');
    await state({ command: 'vim' });
    expect(screen.getByText('vim · src')).toBeTruthy();
    expect(emulator().need.full()).toBe(false);
    await state({ alternate_on: true });
    expect(emulator().need.full()).toBe(true);
  });

  it('goes to vpc-root for one of root, and carries its mark', async () => {
    const { link, container } = await open({ id: 't22222222' });
    expect(link.ran.at(-1)).toMatchObject({ id: 'term.root.attach', signed: true });
    expect(screen.getByText('root')).toBeTruthy();
    expect(container.textContent).toContain('root on mercy');
  });

  it('opens a session of Claude, and does not offer to close it', async () => {
    const { link } = await open({ id: 'c0123456789' });
    expect(link.ran.at(-1)).toMatchObject({ id: 'term.attach', args: { id: 'c0123456789' } });
    fireEvent.click(screen.getByRole('button', { name: 'More' }));
    expect(await screen.findByText('Stop or restart Claude')).toBeTruthy();
    expect(screen.queryByText('Close')).toBeNull();
    expect(screen.queryByLabelText('Name')).toBeNull();
  });

  it('says that keys are lost while the PC is away, and comes back by itself', async () => {
    await open();
    await settle(async () => wire().breaks());
    emulator().need.on.data(new TextEncoder().encode('x'));
    expect(await screen.findByText('Not sent: mercy does not answer.')).toBeTruthy();
    expect(await screen.findByText(/Reconnecting to mercy/)).toBeTruthy();
    await waitFor(() => expect(FakeWire.all).toHaveLength(2), { timeout: 2000 });
    await settle(async () => wire().say({ t: 'ok', id: 't11111111', title: 'build', root: false }));
    expect(screen.queryByText(/Reconnecting/)).toBeNull();
    expect(wire().keys).toBe('');
  });

  it('says when the page goes into the background and when he looks again', async () => {
    const away = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
    await open();
    const last = () => wire().sent.filter(({ t }) => t === 'seen').at(-1);
    expect(last()).toEqual({ t: 'seen', on: true });
    for (const hidden of [true, false]) {
      away.mockReturnValue(hidden);
      document.dispatchEvent(new Event('visibilitychange'));
      expect(last()).toEqual({ t: 'seen', on: !hidden });
    }
    away.mockRestore();
  });

  it('ends its view when the PC is locked, and shows the way back', async () => {
    const { link } = await open();
    const picture = () => screen.getByRole('application').getAttribute('aria-disabled');
    await waitFor(() => expect(picture()).toBeNull());
    await settle(async () => link.set({ unlocked: false }));
    expect(await screen.findByText('mercy is locked. What runs here goes on.')).toBeTruthy();
    expect(picture()).toBe('true');                                        // the greyed picture takes no keys: a screen reader hears that too
    expect(wire().readyState).toBe(3);
    await settle(async () => link.set({ unlocked: true }));
    await waitFor(() => expect(FakeWire.all).toHaveLength(2));
  });

  it('says how it ended', async () => {
    const gone = vi.fn();
    await open({ props: { onGone: gone } } as RenderAreaOptions);
    await settle(async () => wire().say({ t: 'exit', status: 3 }));
    expect(screen.getByText(/It has ended with 3/)).toBeTruthy();
    expect(screen.getByRole('application').hasAttribute('data-old')).toBe(false);     // he reads it: it is not greyed like a picture that may be old
    await settle(async () => wire().say({ t: 'error', code: 'not_found', msg: 'x' }));
    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(gone).toHaveBeenCalledOnce();
  });

  it('offers nothing that types into one that has ended, and says why a key does not go', async () => {
    await open();
    const type = (text: string) => settle(async () => emulator().need.on.data(new TextEncoder().encode(text)));
    await settle(async () => wire().say({ t: 'exit', status: 3 }));
    await type('\x1b[O');                                                  // he looked at another window: xterm says it by itself
    await type('\x1b[<0;5;5M');
    expect(screen.queryByText(/^Not sent: build/)).toBeNull();
    await type('x');
    expect(await screen.findByText('Not sent: build has ended.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Commands' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'More' }));
    expect(await screen.findByText('Copy screen')).toBeTruthy();
    expect([screen.queryByText('Paste'), screen.queryByText('Commands')]).toEqual([null, null]);
  });

  it('says of one that a signal ended that it can still be read, without a number', async () => {
    await open();
    await settle(async () => {
      wire().say({ t: 'state', alternate_on: false, mouse: false, command: '', folder: '/home/mercy', dead: true, status: null });
      wire().say({ t: 'exit', status: null });
    });
    expect(screen.getByText('It has ended. You can still read it and copy from it.')).toBeTruthy();
    expect(saysOf(row('t1', { folder: '/home/mercy', command: '', dead: true, status: null }), '/home/mercy')).toBe('~ ·\u00a0ended');
  });

  it('closes after a question, on request with everything that it started', async () => {
    const gone = vi.fn();
    const { link } = await open({ props: { onGone: gone } } as RenderAreaOptions);
    fireEvent.click(screen.getByRole('button', { name: 'More' }));
    fireEvent.click(await screen.findByRole('switch', { name: 'Also stop what it started' }));
    fireEvent.click(screen.getByText('Close'));
    expect(await askedText()).toBe('Close build on mercy? What runs in it stops.');
    expect(link.ran.some(({ id }) => id === 'term.close')).toBe(false);
    await sayYes();
    await waitFor(() => expect(gone).toHaveBeenCalledOnce());
    expect(link.ran.at(-1)).toMatchObject({ id: 'term.close', args: { id: 't11111111', everything: true } });
  });

  it('is renamed, and one of root through vpc-root', async () => {
    const { link } = await open({ id: 't22222222' });
    fireEvent.click(screen.getByRole('button', { name: 'More' }));
    fireEvent.change(await screen.findByLabelText('Name'), { target: { value: 'logs' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'term.root.rename', args: { id: 't22222222', title: 'logs' } }));
    expect(screen.queryByRole('switch', { name: 'Also stop what it started' })).toBeNull();    // of root nothing may stay behind anyway
  });
});

describe('pasting', () => {
  it('sends one line at once, without control characters, and asks before several', async () => {
    const { link } = await open();
    await settle(async () => emulator().need.on.pasted('ls\x1b[201~\x03 -la\n'));
    expect(wire().keys).toBe('ls[201~ -la');
    await settle(async () => emulator().need.on.pasted('eins\r\nzwei\ndrei\x07'));
    expect(wire().keys).toBe('ls[201~ -la');
    expect(await screen.findByText('Paste 3 lines into build?')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Paste 3 lines' }));
    await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'term.paste', args: { id: 't11111111', text: 'eins\nzwei\ndrei' } }));
    expect(wire().keys).toBe('ls[201~ -la');                                 // no Enter goes with it
  });
});

describe('links', () => {
  it('shows a whole address before it opens, and opens nothing but the web', async () => {
    const opened = vi.fn();
    vi.stubGlobal('open', opened);
    await open();
    await settle(async () => emulator().need.on.link('https://claude.ai/code/x?y=1'));
    expect(await screen.findByText('https://claude.ai/code/x?y=1')).toBeTruthy();
    expect(opened).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    expect(opened.mock.calls[0][0]).toBe('https://claude.ai/code/x?y=1');
    await settle(async () => emulator().need.on.link('javascript:alert(1)'));
    expect(await screen.findByText('javascript:alert(1)')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Open' })).toBeNull();
  });

  it('asks the PC about a path before it offers anything', async () => {
    const seen = vi.fn();
    const stat = vi.fn(({ path }: { path: string }) => { if (path.endsWith('gone.ts')) throw new VpcError('not_found', 'x'); return { path, type: 'file', size: 2048 }; });
    await open({
      props: { onPath: seen }, acts: { 'files.stat': stat }, areas: [{ id: 'code', tab: 'files', title: 'Code', icon: () => null, order: 1, Page: () => null }],
    } as RenderAreaOptions);
    await state();
    await settle(async () => emulator().need.on.path({ from: 0, to: 9, path: '../app.ts', line: 42, column: 7 }));
    expect(await screen.findByText('2.0 KB · line 42, column 7')).toBeTruthy();
    expect(screen.getByText('/home/mercy/CODE_FILES/face_detect/app.ts')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Open in the editor' }));
    expect(seen).toHaveBeenCalledWith('/home/mercy/CODE_FILES/face_detect/app.ts', 42, 7);
    await settle(async () => emulator().need.on.path({ from: 0, to: 9, path: 'gone.ts', line: 1 }));
    expect(await screen.findByText('There is nothing with that name on mercy.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Show in Files' })).toBeNull();
  });

  it('shows in Files the folder that holds a file, and a folder itself', async () => {
    await open({ acts: { 'files.stat': ({ path }: { path: string }) => ({ path, type: path.endsWith('.ts') ? 'file' : 'dir', size: 2048 }) } } as RenderAreaOptions);
    await state();
    const show = async (path: string) => {
      await settle(async () => emulator().need.on.path({ from: 0, to: 9, path }));
      fireEvent.click(await screen.findByRole('button', { name: 'Show in Files' }));
      return window.history.state.path;
    };
    // The Files page lists what it is given: a file there would answer "That is not a folder."
    expect(await show('../app.ts')).toEqual(['mercy', 'files', 'at', '/home/mercy/CODE_FILES/face_detect']);
    expect(await show('../lib')).toEqual(['mercy', 'files', 'at', '/home/mercy/CODE_FILES/face_detect/lib']);
  });

  it('leaves the clipboard alone until he says so', async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { clipboard: { writeText } }));
    await open();
    await settle(async () => emulator().need.on.copied('<img src=x>'));
    expect(await screen.findByText('<img src=x>')).toBeTruthy();
    expect(writeText).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Copy' }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith('<img src=x>'));
  });
});

it('keeps few keys of a computer for the app', async () => {
  const own = vi.fn();
  await open({ props: { onOwnKey: own }, acts: { 'term.history': { text: 'x' } } } as RenderAreaOptions);
  const held = { ctrlKey: true, shiftKey: true };
  expect(emulator().key({ ...held, code: 'ArrowRight' })).toBe(true);
  expect(emulator().key({ ...held, code: 'KeyE' })).toBe(true);
  expect(emulator().key({ ctrlKey: true, code: 'Backquote' })).toBe(true);
  expect(own.mock.calls.flat()).toEqual(['next', 'split', 'editor']);
  for (const code of ['KeyC', 'KeyF', 'KeyP', 'KeyR', 'KeyW', 'KeyD']) expect(emulator().key({ ctrlKey: true, code })).toBe(false);
  expect(emulator().key({ ...held, code: 'KeyV' })).toBe(false);             // the browser pastes
  await settle(async () => { emulator().key({ ...held, code: 'KeyF' }); });
  expect(await screen.findByLabelText('Find in build')).toBe(document.activeElement);
});

it('says PowerShell on a PC with Windows, and none of the words of Linux', async () => {
  const { container } = await open({
    system: 'windows', id: 't33333333', topics: { terms: { rows: [row('t33333333', { title: 'logs', root: true, folder: 'C:\\Users\\x', command: 'pwsh' })] } },
  });
  await state({ command: 'pwsh', folder: 'C:\\Users\\x' });
  expect(within(container).getByText('administrator')).toBeTruthy();
  expect(within(container).getByText('pwsh · x')).toBeTruthy();
  expect(container.textContent).not.toMatch(/\bTerminal\b|As root|\broot\b|Super/);
});
