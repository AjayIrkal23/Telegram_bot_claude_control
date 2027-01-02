/** "Web login" on This app: which PCs it offers, what a shared PC says, and a sign-in page that the joining of its PC overtook. */
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { VpcError } from '../net/error.ts';
import { getConfig, startApp } from '../state/app.ts';
import { useLink } from '../state/hooks.ts';
import { replace } from '../state/nav.ts';
import { toasts } from '../state/overlays.ts';
import { loadAgain } from '../shell/newBuild.ts';
import { holdToConfirm, renderApp, renderArea, sayYes, typePin } from '../testing.tsx';
import { Browsers } from './Browsers.tsx';
import { LoginSection } from './LoginSection.tsx';
import { askSignOut } from './SignOut.tsx';

vi.mock('../shell/newBuild.ts', async (real) => ({ ...await real(), loadAgain: vi.fn() }));
afterEach(() => { replace([]); vi.unstubAllGlobals(); });

const stands = { set: true, user: 'ajay', since: null, control: 'phone', hold: false, key: 'k', shows: [], trusts: null, off: false, closed_until: null, belongs_to: null };
const press = (name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole('button', { name })); });
/** The list of a shared PC's own page, or of one with a single PC: only those of `names`. */
const listOnly = (...names: string[]) => { const { pcs } = getConfig(); pcs.splice(0, pcs.length, ...pcs.filter(({ name }) => names.includes(name))); };

test('the PC with the web login offers to show a shared PC too', async () => {
  const { links } = renderArea(<LoginSection />, { act: (id) => (id === 'vpc.login.get' ? stands : true) });
  expect(links.girni.get().ready?.pc.shared).toBe(true);
  await waitFor(() => expect(screen.getByText('Show girni too?')).toBeTruthy());
});

test('a yes there has that PC take the passes, and this one then gives them, though the first answers nothing', async () => {
  const asked: string[] = [];
  const { links } = renderArea(<LoginSection />, { act: (id) => { asked.push(id); return id === 'vpc.login.get' ? stands : null; } });
  await waitFor(() => expect(screen.getByText('Show girni too?')).toBeTruthy());
  await act(async () => { links.girni.set({ ready: { ...links.girni.get().ready!, root_pub: 'r' } }); });
  await press('Show girni');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(asked).toContain('vpc.login.trust'));
  await waitFor(() => expect(asked).toContain('vpc.login.show'));
});

test('a shared PC that holds a login of its own offers to show no other PC', async () => {
  renderArea(<LoginSection />, { pc: 'girni', more: ['attic'], act: (id) => (id === 'vpc.login.get' ? stands : true) });
  listOnly('girni');
  await waitFor(() => expect(screen.getByText('Name ajay')).toBeTruthy());
  expect(screen.queryByText(/^Show (mercy|attic) too\?$/)).toBeNull();
});

test.each([
  ['that had a web login', 'ajay', 'mercy is yours alone. Set the web login there; the one on this PC ends. Take a new password; the old one was typed on a shared PC.'],
  ['that never had one', '', 'The web login lies on a PC that is yours alone: mercy.'],
])('the own page of a shared PC lists only itself: the answer names the PC of his alone, on one %s', async (_, user, says) => {
  renderArea(<LoginSection />, { pc: 'girni', act: (id) => (id === 'vpc.login.get' ? { ...stands, set: false, user, belongs_to: 'mercy' } : true) });
  listOnly('girni');
  await waitFor(() => expect(screen.getByText(says)).toBeTruthy());
  expect(screen.queryByRole('button', { name: /password/ })).toBeNull();
});

test('a sign-in page that was open before its PC joined one of his alone loads itself again when it is refused', async () => {
  const view = renderApp([], { page: 'girni', unlocked: false });
  await act(async () => { view.links.girni.set({ state: 'unpaired', loginOffered: true, refusal: null }); });
  vi.spyOn(view.links.girni, 'signIn').mockRejectedValue(new VpcError('wrong_login', 'Name or password is wrong.'));
  let home: string | null = null;
  vi.stubGlobal('fetch', vi.fn(async () => ({ json: async () => ({ ...getConfig(), home }) })));
  const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label, { selector: 'input' }), { target: { value } });
  const tryOnce = async () => { type('Name', 'ajay'); type('Password', 'correct horse battery'); await press('Sign in'); };
  await tryOnce();
  expect(loadAgain).not.toHaveBeenCalled();             // a wrong password alone changes nothing
  home = 'pc.test';
  await tryOnce();
  await waitFor(() => expect(loadAgain).toHaveBeenCalledTimes(1));
});

test.each([['one PC', ['mercy']], ['two PCs', ['mercy', 'girni']]])('signing out while no PC is connected says so, not "Signed out.": %s', async (_, names) => {
  const view = renderApp([], {});
  toasts.set([]);
  startApp(getConfig(), names.map((name) => view.links[name]), []);
  const ask = vi.spyOn(view.links.mercy, 'root').mockRejectedValue(new VpcError('offline', 'mercy is not connected.'));
  await act(async () => { for (const name of names) view.links[name].set({ state: 'offline' }); });
  await act(async () => { void askSignOut(view.links.mercy); });
  await press('Sign out');
  await waitFor(() => expect(toasts.get().map(({ text }) => text)).toContain('mercy is not connected.'));
  expect(ask).toHaveBeenCalledWith('auth.signout', {});
  expect(toasts.get().map(({ text }) => text)).not.toContain('Signed out.');
});

const said = () => toasts.get().map(({ text }) => text);

test('"Sign out" on all his PCs names the PC that is away, not only "Signed out."', async () => {
  const view = renderApp([], {});
  toasts.set([]);
  await act(async () => { view.links.mercy.set({ state: 'offline' }); });       // the PC of this page, where the password is
  await act(async () => { void askSignOut(view.links.girni); });
  await press('Sign out');
  await waitFor(() => expect(said()).toEqual(['Signed out of girni. mercy is not connected; sign out there when it is back.']));
});

test('one browser is removed, in the row as in the question: it is forgotten and has to be let in again', async () => {
  const devices = { rows: [{ id: 'a', label: 'Chrome on Linux', control: true, login: { at: 1 }, last_used: null }] };
  const Of = () => <Browsers link={useLink()!} />;
  const view = renderArea(<Of />, { topics: { devices } });
  await press('Remove');
  expect(screen.getByText('Remove Chrome on Linux from mercy?')).toBeTruthy();
  await sayYes();
  await waitFor(() => expect(view.link.ran.at(-1)).toMatchObject({ id: 'vpc.devices.remove', args: { device: 'a' } }));
});

test('"Sign out everywhere" names every PC that was not asked, also one that is still connecting', async () => {
  const devices = { rows: [{ id: 'a', label: 'Chrome on Linux', control: true, login: { at: 1 }, last_used: null }] };
  const Of = () => <Browsers link={useLink()!} />;
  const view = renderArea(<Of />, { topics: { devices }, more: ['studio'] });
  toasts.set([]);
  await act(async () => { view.links.girni.set({ state: 'connecting' }); view.links.studio.set({ state: 'offline' }); });
  await press('Sign out everywhere');
  await sayYes();
  await waitFor(() => expect(said()).toEqual(['Signed out of mercy. girni and studio are not connected; sign out there when they are back.']));
});

test('a PC whose door for browsers is closed is named too: it was not asked, and this browser looks there again later', async () => {
  const view = renderApp([], {});
  toasts.set([]);
  await act(async () => { view.links.mercy.set({ state: 'unpaired', refusal: { code: 'door_closed', msg: '' } }); });
  await act(async () => { void askSignOut(view.links.girni); });
  await press('Sign out');
  await waitFor(() => expect(said()).toEqual(['Signed out of girni. mercy is not connected; sign out there when it is back.']));
});

test('with one PC, the question about the browsers and signing out speak of that one', async () => {
  const devices = { rows: [{ id: 'a', label: 'Chrome on Linux', control: true, login: { at: 1 }, last_used: null }] };
  const Of = () => <Browsers link={useLink()!} />;
  const { link } = renderArea(<Of />, { topics: { devices } });
  startApp(getConfig(), [link], []);
  await press('Sign out everywhere');
  expect(screen.getByText('Sign every password browser out of mercy? This browser stays connected.')).toBeTruthy();
  await act(async () => { void askSignOut(link); });
  expect(screen.getByText('Sign out of mercy on this device?')).toBeTruthy();
  expect(screen.queryByRole('checkbox')).toBeNull();
});
