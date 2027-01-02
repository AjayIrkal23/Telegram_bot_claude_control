import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { requestUnlock } from '../act/unlock.tsx';
import { VpcError } from '../net/error.ts';
import { getConfig } from '../state/app.ts';
import { replace } from '../state/nav.ts';
import { toasts } from '../state/overlays.ts';
import { holdToConfirm, renderApp, renderArea, typePin } from '../testing.tsx';
import { passwordWrong } from '../lib/password.ts';
import { LoginSection } from './LoginSection.tsx';
import { askPassword } from './SetPassword.tsx';

afterEach(() => replace([]));

/** The serving PC knows nothing of this browser yet: the page of a browser that opens the address. */
async function visitor() {
  const view = renderApp([], { page: 'mercy', unlocked: false });
  await act(async () => { Object.values(view.links).forEach((link) => link.set({ state: 'unpaired', loginOffered: true, refusal: null })); });
  return view;
}

const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label, { selector: 'input' }), { target: { value } });
const press = (name: string) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });

test('the login page names no PC, is a real form, and hands name and password to the PC', async () => {
  const { link } = await visitor();
  const signIn = vi.spyOn(link, 'signIn');
  expect(document.body.textContent).not.toMatch(/mercy|girni/);
  const name = screen.getByLabelText('Name', { selector: 'input' });
  expect([name.getAttribute('name'), name.getAttribute('autocomplete')]).toEqual(['username', 'username']);
  expect(screen.getByLabelText('Password', { selector: 'input' }).getAttribute('autocomplete')).toBe('current-password');
  type('Name', 'ajay');
  type('Password', 'correct horse battery');
  await press('Sign in');
  expect(signIn).toHaveBeenCalledWith('ajay', 'correct horse battery', false, undefined);
  expect((screen.getByLabelText('Password', { selector: 'input' }) as HTMLInputElement).value).toBe('');
});

test('"Sign in" with an empty field says so at the field, in the words of the app, and sends nothing', async () => {
  const { link } = await visitor();
  const signIn = vi.spyOn(link, 'signIn');
  await press('Sign in');
  expect(screen.getByRole('alert').textContent).toBe('Type your name.');
  fireEvent.input(screen.getByLabelText('Name', { selector: 'input' }), { target: { value: 'ajay' } });
  expect(screen.queryByRole('alert')).toBeNull();
  await press('Sign in');
  const password = screen.getByLabelText('Password', { selector: 'input' });
  expect([screen.getByRole('alert').textContent, password.getAttribute('aria-invalid'), document.activeElement === password]).toEqual(['Type your password.', 'true', true]);
  expect(signIn).not.toHaveBeenCalled();
});

test('on a PC that others use, the sign-in and the new password say so above their fields', async () => {
  const view = renderApp([], { page: 'girni', unlocked: false });
  await act(async () => { Object.values(view.links).forEach((link) => link.set({ state: 'unpaired', loginOffered: true, refusal: null })); });
  const above = (label: string) => screen.getByText(/could read this password/).compareDocumentPosition(screen.getByLabelText(label, { selector: 'input' }));
  expect(above('Name')).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  view.unmount();
  renderArea(<span />, { pc: 'girni' });
  await act(async () => { void askPassword(getConfig().pcs.find(({ name }) => name === 'girni')!); });
  expect(above('New password')).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
});

test('"Set" stands below what scrolls in the sheet and still sends its form', async () => {
  renderArea(<span />, { pc: 'girni' });
  let named: Promise<unknown>;
  await act(async () => { named = askPassword(getConfig().pcs.find(({ name }) => name === 'girni')!, 'ajay'); });
  type('New password', 'correct horse battery');
  type('The same again', 'correct horse battery');
  expect(screen.getByLabelText('Name', { selector: 'input' }).closest('form')!.textContent).not.toContain('Set');
  await press('Set');
  expect(await named!).toEqual({ user: 'ajay', password: 'correct horse battery' });
});

test('a closed day says so and takes a code from the phone', async () => {
  const { link } = await visitor();
  const signIn = vi.spyOn(link, 'signIn').mockRejectedValue(new VpcError('busy', 'New places cannot sign in until tomorrow.', { why: 'day' }));
  type('Name', 'ajay');
  type('Password', 'correct horse battery');
  await press('Sign in');
  expect(screen.getByRole('alert').textContent).toBe('New places cannot sign in until tomorrow.');
  type('Code from your phone', '4829 1307');
  type('Password', 'correct horse battery');
  await press('Sign in');
  expect(signIn).toHaveBeenLastCalledWith('ajay', 'correct horse battery', false, '48291307');
});

test('another way in says "your PC" and not its name', async () => {
  await visitor();
  await press('Another way in');
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Connect this browser to your PC');
  expect(document.body.textContent).not.toMatch(/mercy|girni/);
});

test('a browser that only signed in is asked for the yes on his phone before any PIN', async () => {
  const { link } = renderApp(['mercy', 'overview'], { unlocked: false });
  await act(async () => { link.set({ control: false, first: 'phone' }); });
  let answer: Promise<boolean>;
  await act(async () => { answer = requestUnlock(link); });
  expect(screen.getByText('First time on this browser. Confirm it on your phone, once.')).toBeTruthy();
  expect(screen.queryByText('Unlock mercy')).toBeNull();
  await act(async () => { link.set({ control: true }); });
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Unlock mercy' })).toBeTruthy());
  await act(async () => { link.set({ unlocked: true }); });
  await expect(answer!).resolves.toBe(true);
});

test('a browser that signed in can sign out, at all of his PCs', async () => {
  const { link, links } = renderApp(['mercy', 'settings', 'app']);
  await act(async () => { link.set({ lookUntil: Date.now() / 1000 + 3600 }); });
  const out = [link, links.girni].map((one) => vi.spyOn(one, 'root'));
  await press('Sign out');
  expect(screen.getByText('Sign out of mercy on this device?')).toBeTruthy();
  await act(async () => { fireEvent.click([...document.querySelectorAll('dialog[open] button')].find((one) => one.textContent === 'Sign out')!); });
  for (const spy of out) expect(spy).toHaveBeenCalledWith('auth.signout', {});
});

test('"Your PCs" on This app opens the list of them', async () => {
  const pcs = { me: { name: 'mercy', host: 'm.test', shared: false, build: '2026-12-25.1' }, listing: 'm.test', invite: null, joining: null, installer: null,
    peers: [{ name: 'attic', host: 'attic.test', shared: true, online: true, away: false, heard: null, others: [], claims_alone: false, bot: null }],
    bot: { id: 1, username: 'my_bot', state: 'ok', names: [], old: [] } };
  renderApp(['mercy', 'settings', 'app'], { topics: { pcs } });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: /Your PCs/ })); });
  await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Your PCs' }).length).toBeGreaterThan(0));
  expect(screen.getByRole('button', { name: /this one · yours alone · version 2026-12-25\.1/ })).toBeTruthy();
  expect(screen.getByRole('button', { name: /attic\s*● connected · shared/ })).toBeTruthy();
});

test('This app says who the web login lets in and changes who gives a new browser control', async () => {
  const asked: [string, unknown][] = [];
  const stands = { set: true, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null };
  renderArea(<LoginSection />, { act: (id, args) => { asked.push([id, args]); return id === 'vpc.login.get' ? stands : true; } });
  await waitFor(() => expect(screen.getByText('Name ajay')).toBeTruthy());
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: /New browsers get control.*after a yes on my phone/ })); });
  await act(async () => { fireEvent.click(screen.getByRole('radio', { name: 'with the PIN' })); });
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(asked).toContainEqual(['vpc.login.control', { way: 'pin' }]));
});

const signInAs = async () => {
  type('Name', 'ajay');
  type('Password', 'correct horse battery');
  await press('Sign in');
};

test('an hour that is full takes the code from his phone too, and a wrong try does not take the field away', async () => {
  const { link } = await visitor();
  const signIn = vi.spyOn(link, 'signIn').mockRejectedValueOnce(new VpcError('busy', 'Too many tries. Wait until 14:05, or take another way in.', { why: 'minutes' }))
    .mockRejectedValue(new VpcError('wrong_login', 'Name or password is wrong.'));
  await signInAs();
  type('Code from your phone', '4829 1307');
  await signInAs();
  await signInAs();
  expect(signIn).toHaveBeenLastCalledWith('ajay', 'correct horse battery', false, '48291307');
});

test('while the PC checks, name and password cannot be typed into', async () => {
  const { link } = await visitor();
  vi.spyOn(link, 'signIn').mockReturnValue(new Promise(() => {}));
  await signInAs();
  for (const label of ['Name', 'Password']) expect((screen.getByLabelText(label, { selector: 'input' }) as HTMLInputElement).readOnly).toBe(true);
});

test('the first control is one sheet however often it is asked for, and does not ask again whose computer this is', async () => {
  const { link } = renderApp(['mercy', 'overview'], { unlocked: false });
  await act(async () => { link.set({ control: false, first: 'phone' }); });
  await act(async () => { void requestUnlock(link); void requestUnlock(link); });
  expect(screen.getAllByText('First time on this browser. Confirm it on your phone, once.')).toHaveLength(1);
  expect(screen.queryByRole('radiogroup', { name: 'Whose computer is this?' })).toBeNull();
});

test('a browser that came by a code can sign in with the password from the unlock sheet, at the PC of the web login', async () => {
  const { link } = renderApp(['mercy', 'overview'], { unlocked: false });
  await act(async () => { link.set({ loginOffered: true }); });
  const signIn = vi.spyOn(link, 'signIn');
  await act(async () => { void requestUnlock(link); });
  await press('Sign in with name and password');
  expect(screen.queryByLabelText('Stay signed in on this device')).toBeNull();      // it is known here: that stays as it was
  await signInAs();
  expect(signIn).toHaveBeenCalledWith('ajay', 'correct horse battery', true, undefined);
});

test('the unlock sheet offers no password where none is set, or where this browser looks with it already', async () => {
  const { link } = renderApp(['mercy', 'overview'], { unlocked: false });
  await act(async () => { link.set({ loginOffered: true, lookUntil: Date.now() / 1000 + 3600 }); });
  await act(async () => { void requestUnlock(link); });
  expect(screen.queryByRole('button', { name: 'Sign in with name and password' })).toBeNull();
});

test('a web login that cannot be read says why and is read again, and never asks an unlocked PC to be unlocked', async () => {
  const stands = { set: true, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null };
  let broken = true;
  renderArea(<LoginSection />, { act: () => { if (broken) throw new VpcError('failed', 'The login of mercy could not be read.'); return stands; } });
  expect(screen.queryByText('Unlock to see how it stands.')).toBeNull();
  await waitFor(() => expect(screen.getByText('The login of mercy could not be read.')).toBeTruthy());
  broken = false;
  await press('Try again');
  expect(screen.getByText('Name ajay')).toBeTruthy();
});

test('showing a PC that is not connected says so', async () => {
  const stands = { set: true, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null };
  const { links } = renderArea(<LoginSection />, { more: ['attic'], act: (id) => (id === 'vpc.login.get' ? stands : true) });
  await act(async () => { links.attic.set({ state: 'offline', ready: null }); });
  await waitFor(() => expect(screen.getByText('Show attic too?')).toBeTruthy());
  const row = screen.getByText('Show attic too?').closest('div')!.parentElement!;       // girni is offered too
  await act(async () => { fireEvent.click(within(row).getByRole('button', { name: 'Show attic' })); });
  expect(toasts.get().map(({ text }) => text)).toContain('attic is not connected.');
});

test('a PC that is shown already can be shown again: after "Not me" there it takes no passes any more', async () => {
  const stands = { set: true, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: ['attic.example.in'], trusts: null, off: false, closed_until: null };
  const asked: [string, unknown][] = [];
  const { links } = renderArea(<LoginSection />, { more: ['attic'], act: (id, args) => { asked.push([id, args]); return id === 'vpc.login.get' ? { ...stands, shows: [links.attic.pc.host] } : true; } });
  await waitFor(() => expect(screen.getByText('Shows attic')).toBeTruthy());
  expect(screen.queryByText('Show attic too?')).toBeNull();
  await act(async () => { links.attic.set({ ready: { ...links.attic.get().ready!, root_pub: 'r' } }); });
  await press('Show again');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(asked).toContainEqual(['vpc.login.trust', { host: links.mercy.pc.host, key: 'k', on: true }]));
});

test.each([
  ['since a PC of his alone joined', {},'mercy is yours alone. Set the web login there; the one on this PC ends. Take a new password; the old one was typed on a shared PC.'],
  ['when that PC has not been heard of for a day', { heard: Date.now() / 1000 - 90_000 }, 'Is mercy gone for good? Take it off under Your PCs; then the web login can be set here.'],
])('on a shared PC with a web login of its own, %s, the section says what to do', async (_, { heard }: { heard?: number }, says) => {
  const stands = { set: false, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null, belongs_to: 'mercy' };
  const pcs = { peers: [{ name: 'mercy', online: !heard, heard: heard ?? null }] };
  renderArea(<LoginSection />, { pc: 'girni', topics: { pcs }, act: (id) => (id === 'vpc.login.get' ? stands : true) });
  await waitFor(() => expect(screen.getByText(says)).toBeTruthy());
});

test.each([
  ['short', 'ajay', 'At least 12 characters.'],
  ['123456123456123456', 'ajay', 'That is one character, or a row like 123456, again and again.'],
  ['aaaaaaaaaaaaaa', 'ajay', 'That is one character, or a row like 123456, again and again.'],
  ['ajay-is-my-name', 'AJAY-IS-MY-NAME', 'The name stands in it.'],
  ['correct horse battery staple', 'ajay', null],
])('the password %s: %s says %s', (password, name, says) => {
  expect(passwordWrong(password, name)).toBe(says);
});
