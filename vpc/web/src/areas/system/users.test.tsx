import { act, cleanup, fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText, holdToConfirm, renderArea, typePin } from '../../core/testing.tsx';
import { UsersPage } from './UsersPage.tsx';

const users = { rows: [
  { name: 'mercy', uid: 1000, full: 'Ajay', admin: true, shell: '/bin/zsh', me: true },
  { name: 'guest', uid: 1001, full: '', admin: false, shell: '/bin/bash', me: false },
] };
const acts = (id: string) => (id === 'settings.list' ? [] : true);
const show = (topic: unknown = users, answer: (id: string) => unknown = acts) => renderArea(<UsersPage />, { act: answer, topics: { users: topic } });
const confirm = async () => { await holdToConfirm(); await typePin(); };
const ran = (view: ReturnType<typeof show>, id: string) => view.link.ran.filter((one) => one.id === id);
const press = (name: string | RegExp) => act(async () => { fireEvent.click(await screen.findByRole('button', { name })); });
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const off = (name: string) => (screen.getByRole('button', { name }) as HTMLButtonElement).disabled;
const fill = async () => { await press('Add'); type('Short name', 'anna'); type('Password', 'long enough'); };

describe('the accounts that vpc-root takes', () => {
  it('offers Add user only for a name, a full name and a password that the PC takes, and says why not', async () => {
    show();
    await press('Add');
    type('Password', 'long enough');
    type('Short name', '_anna');
    expect(screen.getByText('Small letters, digits, - and _, beginning with a letter.')).toBeTruthy();
    expect(off('Add user')).toBe(true);
    type('Short name', 'guest');
    expect(screen.getByText('mercy has a user guest already.')).toBeTruthy();
    expect(off('Add user')).toBe(true);
    type('Short name', 'anna');
    type('Full name', 'Anna, of the office');
    expect(screen.getByText('Without : and ,')).toBeTruthy();
    expect(off('Add user')).toBe(true);
    type('Full name', 'Anna');
    type('Password', 'short');
    expect(screen.getByText(/^8 characters or more/)).toBeTruthy();
    expect(off('Add user')).toBe(true);
    type('Password', 'long\tenough');
    expect(off('Add user')).toBe(true);
    type('Password', 'long enough');
    expect(off('Add user')).toBe(false);
  });

  it('keeps Set password off for a short one', async () => {
    show();
    await press(/^guest/);
    type('New password', 'neu');
    expect(off('Set password')).toBe(true);
    expect(screen.getByText(/^8 characters or more/)).toBeTruthy();
  });

  it('keeps the sheet of a user open while the list is read again', async () => {
    let reads = 0;
    const view = show(() => (reads++ ? undefined : users));
    await press(/^guest/);
    fireEvent.click(await screen.findByRole('switch', { name: 'Administrator' }));
    await holdToConfirm();
    await typePin();
    await vi.waitFor(() => expect(reads).toBe(2));          // asked again, and the PC has not answered yet
    expect(screen.getByRole('switch', { name: 'Administrator' })).toBeTruthy();
    expect(screen.getByRole('button', { name: /^guest/ })).toBeTruthy();
    await act(async () => view.link.tell('users', { rows: [users.rows[0], { ...users.rows[1], admin: true }] }));
    expect(screen.getByRole('switch', { name: 'Administrator' }).getAttribute('aria-checked')).toBe('true');
  });

  it('draws no button for what the PC does not have', async () => {
    const view = show();
    await screen.findByRole('button', { name: 'Add' });
    await act(async () => view.link.set({ actions: new Map() }));
    expect(screen.queryByRole('button', { name: 'Add' })).toBeNull();
    await press(/^guest/);
    expect(screen.queryByRole('switch', { name: 'Administrator' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Delete|Set password/ })).toBeNull();
    cleanup();
  });

  it('takes a copied full name without its odd spaces, and says of an invisible character that it is there', async () => {
    const view = show();
    await fill();
    type('Full name', ' Anna\u00a0 Rao ');
    expect(off('Add user')).toBe(false);
    type('Full name', 'Anna\u200b');
    expect(screen.getByText('It holds an invisible character: type it by hand.')).toBeTruthy();
    expect(off('Add user')).toBe(true);
    type('Full name', ' Anna\u00a0 Rao ');
    await press('Add user');
    await confirm();
    await vi.waitFor(() => expect(ran(view, 'user.add')[0].args).toMatchObject({ full: 'Anna Rao' }));
  });
});

describe('a change of an account that does not go through', () => {
  const half = new VpcError('failed', 'The PC did not take the password. anna is there now, but only half made. Delete that user.');

  it('reads the accounts again when a new one was only half made', async () => {
    let made = false;
    show(() => (made ? { rows: [...users.rows, { ...users.rows[1], name: 'anna' }] } : users), (id) => { if (id === 'user.add') { made = true; throw half; } return acts(id); });
    await fill();
    await press('Add user');
    await confirm();
    expect(await screen.findByText('mercy has a user anna already.')).toBeTruthy();
    expect(screen.getByRole('button', { name: /^anna/ })).toBeTruthy();
  });

  it('reads them again when a deletion takes longer than the answer, and not when he calls it off', async () => {
    let reads = 0;
    show(() => { reads += 1; return reads > 1 ? { rows: [users.rows[0]] } : users; },
      (id) => { if (id === 'user.delete') throw new VpcError('timeout', 'Deleting the files of guest takes longer. It goes on; look again soon.'); return acts(id); });
    await press(/^guest/);
    await press('Delete with files');
    expect(await askedText()).toBe('Delete the user guest and all their files from mercy?');
    await press('Cancel');
    expect(reads).toBe(1);
    await press('Delete with files');
    await confirm();
    await vi.waitFor(() => expect(reads).toBe(2));
    await vi.waitFor(() => expect(screen.queryByRole('button', { name: /^guest/ })).toBeNull());
  });

  it('sends a new account once, however often he presses Enter', async () => {
    const view = show(users, (id) => (id === 'user.add' ? new Promise(() => {}) : acts(id)));
    await fill();
    await press('Add user');
    await confirm();
    await vi.waitFor(() => expect(ran(view, 'user.add')).toHaveLength(1));
    await vi.waitFor(() => expect(screen.queryByRole('button', { name: /^Hold/ })).toBeNull());          // the sheet has gone down
    await act(async () => { fireEvent.submit(screen.getByLabelText('Password').closest('form')!); await new Promise((done) => { setTimeout(done, 50); }); });
    expect(screen.queryByRole('button', { name: /^Hold/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Add user' }).getAttribute('aria-busy')).toBe('true');
  });
});

describe('the page Users while something is wrong', () => {
  it('says above the old accounts that they could not be read again', async () => {
    let reads = 0;
    show(() => (reads++ ? new VpcError('failed', 'The accounts cannot be read.') : users));
    await press(/^guest/);
    fireEvent.click(await screen.findByRole('switch', { name: 'Administrator' }));
    await confirm();
    await vi.waitFor(() => expect(screen.getByRole('alert').textContent).toContain('The accounts cannot be read.'));
    expect(screen.getByRole('button', { name: /^mercy/ }).closest('[data-stale]')!.className).not.toBe('');          // the class greys it
    await press('Try again');
    expect(reads).toBe(3);
  });

  it('a locked PC says so once', async () => {
    const locked = new VpcError('locked', 'mercy is locked.');
    const { container } = renderArea(<UsersPage />, { act: () => { throw locked; }, topics: { users }, unlocked: false });
    await act(async () => {});
    expect(within(container).getAllByText('mercy is locked.')).toHaveLength(1);          // the sheet for the PIN stands outside of it
    expect(within(container).queryByText('Add')).toBeNull();          // beside "Unlock mercy" it would leave the title no room
  });
});
