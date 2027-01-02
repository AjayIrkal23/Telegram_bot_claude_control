import { act, cleanup, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText,holdToConfirm, renderArea, sayYes, typePin } from '../../core/testing.tsx';
import { PowerPage } from './PowerPage.tsx';
import { usedNote } from './quick.tsx';
import { UsersPage } from './UsersPage.tsx';

const row = (id: string, label: string, extra: object = {}) => ({ id, label, kind: 'toggle', value: true, ...extra });
const settings = [
  row('power.mode', 'Power mode', { kind: 'choice', value: 'balanced', options: [{ v: 'balanced', label: 'Balanced' }, { v: 'performance', label: 'Performance' }], act: { id: 'power.profile', arg: 'name' } }),
  row('autologin', 'Automatic login', { act: { id: 'sys.autologin', arg: 'on' } }),
];
const acts = (id: string, args: any) => (id === 'settings.list' ? settings.filter((one) => (args.panel === 'users') === (one.id === 'autologin'))
  : id === 'power.impact' ? { running: [], users: [] } : true);
const sessions = (idle = 190) => ({ rows: [{ id: '2', user: 'docketrun', type: 'x11', state: 'active', remote: false, locked: false, idle_s: idle }] });
const press = (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const confirm = async () => { await holdToConfirm(); await typePin(); };
const last = (view: ReturnType<typeof renderArea>) => view.link.ran.filter((r) => r.id !== 'power.impact' && r.id !== 'settings.list').at(-1);

describe('the page Power', () => {
  const show = (options: Parameters<typeof renderArea>[1] = {}) => renderArea(<PowerPage />, { act: acts, topics: { sessions: sessions() }, ...options });

  it('draws the setting rows of the power panel, and Power mode runs power.profile', async () => {
    const view = show();
    fireEvent.click(await screen.findByRole('button', { name: /^Power modeBalanced/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'Performance' }));
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'power.profile', args: { name: 'performance' } }));
  });

  it.each([
    ['Restart mercy', 'power.reboot', 'Restart mercy in 5 minutes?'], ['Switch mercy off', 'power.off', 'Switch mercy off in 5 minutes?'],
  ])('%s asks with the held button, names the chosen time, and runs %s', async (button, id, question) => {
    const view = show();
    fireEvent.click(await screen.findByRole('button', { name: /^WhenIn 10 seconds/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'In 5 minutes' }));
    await press(button);
    expect((await askedText()).startsWith(question)).toBe(true);
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id, args: { delay_min: 5 }, signed: true }));
  });

  it.each([['Lock desktop', 'power.lock'], ['Screens off', 'power.screen_off']])('%s asks on a PC that others use, with when it was last used', async (button, id) => {
    const view = show({ pc: 'girni' });
    await press(button);
    expect(await askedText()).toMatch(/of girni.*Somebody used it 3 min ago\./);
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id }));
  });

  it('on his own PC Screens on and Unlock and Log out run their actions', async () => {
    const view = show();
    await press('Screens on');
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'power.screen_on' }));
    await press('Unlock desktop');
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'power.unlock' }));
    await press('Log out');
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'power.logout' }));
  });

  it('a restart planned before the page was opened stands there with Cancel', async () => {
    const view = show();
    await act(async () => view.link.set({ changes: [{ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 900, state: 'pending', undo_act: 'power.cancel', endsAt: Date.now() + 900_000 }] }));
    cleanup();
    const again = renderArea(<PowerPage />, { act: acts, topics: { sessions: sessions() } });
    await act(async () => again.link.set({ changes: [{ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 800, state: 'pending', undo_act: 'power.cancel', endsAt: Date.now() + 800_000 }] }));
    expect((await screen.findAllByText(/Restart at \d\d:\d\d/)).length).toBeGreaterThan(0);
    await act(async () => { fireEvent.click(screen.getAllByRole('button', { name: 'Cancel' })[0]); });
    await vi.waitFor(() => expect(last(again)).toMatchObject({ id: 'power.cancel' }));
  });

  it('offers no second plan while one waits: the PC would refuse it after the held button and the PIN', async () => {
    const view = show();
    await screen.findByRole('button', { name: 'Restart mercy' });
    await act(async () => view.link.set({ changes: [{ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 900, state: 'pending', undo_act: 'power.cancel', endsAt: Date.now() + 900_000 }] }));
    expect(screen.queryByRole('button', { name: /^(Restart mercy|Switch mercy off|When.*)$/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Lock desktop' })).toBeTruthy();
    await act(async () => view.link.set({ changes: [] }));
    expect(screen.getByRole('button', { name: 'Restart mercy' })).toBeTruthy();
  });

  it('says why who is logged in is old, or cannot be read', async () => {
    const view = show();
    expect(await screen.findByText('docketrun')).toBeTruthy();
    await act(async () => view.link.tell('sessions', new VpcError('failed', 'logind does not answer.')));
    expect(screen.getByRole('alert').textContent).toBe('logind does not answer.Try again');
    expect(screen.getByText('docketrun')).toBeTruthy();
    cleanup();
    show({ topics: { sessions: new VpcError('failed', 'logind does not answer.') } });
    expect((await screen.findByRole('alert')).textContent).toBe('logind does not answer.Try again');
    expect(screen.queryByText('Nobody is logged in.')).toBeNull();
  });

  it('switches on a PC that this one can wake, and only then', async () => {
    const view = show();
    expect(await screen.findByText('It is on.')).toBeTruthy();                   // girni answers this page
    expect(screen.queryByRole('button', { name: 'Send signal' })).toBeNull();
    await act(async () => view.links.girni.set({ state: 'offline' }));
    await press('Send signal');
    await sayYes();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'power.wake', args: { name: 'girni' } }));
    cleanup();
    show({ pc: 'girni' });
    expect(screen.queryByRole('button', { name: 'Send signal' })).toBeNull();
    expect(await screen.findByText('A server is never put to sleep.')).toBeTruthy();
  });

  it('who is logged in waits with grey bars until the PC answers', async () => {
    show({ topics: {} });
    const group = (await screen.findByText('Logged in')).closest('section')!;
    expect(await within(group).findByRole('status', { name: 'Loading from mercy' })).toBeTruthy();
  });

  it('says who is logged in and when a colleague used a shared desk', async () => {
    show({ pc: 'girni' });
    expect(await screen.findByText('A colleague used the desk 3 min ago.')).toBeTruthy();
    expect(screen.getByText('unlocked')).toBeTruthy();
    cleanup();
    show({ pc: 'girni', topics: { sessions: sessions(4000) } });
    expect(screen.queryByText(/A colleague used/)).toBeNull();
  });

  it('says why there is nothing for the desktop while nobody is logged in', async () => {
    show({ caps: { desktop: false } });
    expect(await screen.findByText('Nobody is logged in at mercy, so there is no desktop.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Lock desktop|Screens off|Log out/ })).toBeNull();
  });

  it('says of a server that it has no desktop, not that nobody is logged in', async () => {
    show({ caps: { desktop: false, gnome: false } });
    expect(await screen.findByText('mercy has no desktop.')).toBeTruthy();
    expect(screen.queryByText(/Nobody is logged in at/)).toBeNull();
  });

  it('draws no button for what the PC does not have', async () => {
    const view = show();
    await screen.findByRole('button', { name: 'Restart mercy' });
    await act(async () => view.link.set({ actions: new Map() }));
    expect(screen.queryByRole('button', { name: /Restart|Switch mercy off|Lock desktop|Log out|Send signal/ })).toBeNull();
    expect(screen.queryByText('Desktop')).toBeNull();
  });

  it('says nothing of a lock for a login that has no screen', async () => {
    const tty = { id: '9', user: 'colleague', type: 'tty', state: 'active', remote: true, locked: false, idle_s: null };
    show({ topics: { sessions: { rows: [...sessions().rows, tty] } } });
    expect(await screen.findByText('from afar')).toBeTruthy();
    expect(screen.getAllByText('unlocked')).toHaveLength(1);
  });

  it('writes the note only for a use within the last hour', () => {
    expect(usedNote([{ idle_s: 10 } as never])).toBe(' Somebody used it 1 min ago.');
    expect(usedNote([{ idle_s: 7200 } as never, { idle_s: null } as never])).toBe('');
    expect(usedNote(undefined)).toBe('');
  });
});

describe('the page Users', () => {
  const users = { rows: [
    { name: 'mercy', uid: 1000, full: 'Ajay', admin: true, shell: '/bin/zsh', me: true },
    { name: 'guest', uid: 1001, full: '', admin: false, shell: '/bin/bash', me: false },
  ] };
  const show = () => renderArea(<UsersPage />, { act: acts, topics: { users } });

  it('draws the automatic login row', async () => {
    const view = show();
    fireEvent.click(await screen.findByRole('switch', { name: 'Automatic login' }));
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'sys.autologin', args: { on: false } }));
  });

  it('adds a user with the password in the sealed part only', async () => {
    const view = show();
    await press('Add');
    fireEvent.change(screen.getByLabelText('Short name'), { target: { value: 'anna' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'sehr geheim' } });
    await press('Add user');
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'user.add', args: { name: 'anna', admin: false }, secret: { password: 'sehr geheim' } }));
    expect(JSON.stringify(last(view)!.args)).not.toContain('geheim');
  });

  it('does not offer to change or delete the desktop user', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: /^mercy/ }));
    expect(await screen.findByText(/This is the desktop user/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Delete/ })).toBeNull();
    expect(screen.queryByRole('switch', { name: 'Administrator' })).toBeNull();
  });

  it('gives administrator rights, sets a password and deletes with or without files', async () => {
    const view = show();
    fireEvent.click(await screen.findByRole('button', { name: /^guest/ }));
    fireEvent.click(await screen.findByRole('switch', { name: 'Administrator' }));
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'user.admin', args: { name: 'guest', on: true } }));
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'neues geheim' } });
    await press('Set password');
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'user.password', secret: { password: 'neues geheim' } }));
    await press('Delete with files');
    await confirm();
    await vi.waitFor(() => expect(last(view)).toMatchObject({ id: 'user.delete', args: { name: 'guest', remove_files: true } }));
  });
});
