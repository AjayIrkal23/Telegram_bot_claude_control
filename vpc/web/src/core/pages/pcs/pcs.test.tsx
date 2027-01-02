import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, inject, test, vi } from 'vitest';
import { PcBadge } from '../../kit/PcBadge.tsx';
import { VpcError } from '../../net/error.ts';
import { auditText } from '../auditText.ts';
import { holds } from '../../state/hold.ts';
import { keep } from '../../state/keep.ts';
import { toasts } from '../../state/overlays.ts';
import { INVITED } from '../../state/pcs.ts';
import { holdToConfirm, renderApp, renderArea, typePin } from '../../testing.tsx';
import type { PcsTopic, PeerRow } from '../../types/pcs.ts';
import { PcsPage } from './PcsPage.tsx';

const [first, second] = inject('registry').pcs;
const NOW = Math.floor(Date.now() / 1000);
afterEach(() => localStorage.clear());

const peer = (over: Partial<PeerRow>): PeerRow => ({
  name: 'attic', host: 'attic.test', root_pub: 'AA', shared: false, since: NOW - 86_400 * 9, online: true, away: false, heard: null, page: 'mine',
  claims_alone: false, outdated: null, build: '2026-12-24.1', bot: { id: 7, username: 'my_bot', state: 'ok' }, old_token: false, others: [], ...over,
});
const topic = (over: Partial<PcsTopic> = {}): PcsTopic => ({
  me: { name: first.name, host: first.host, shared: false, build: '2026-12-25.1' }, listing: first.host,
  peers: [peer({ name: second.name, host: second.host, shared: true }), peer({ online: false, heard: NOW - 90_000 })], invite: null, joining: null,
  bot: { id: 7, username: 'my_bot', state: 'ok', names: [first.name, second.name, 'attic', 'studio'], old: [] },
  installer: { path: '/opt/vpc/release/docketrun-assist_2026.12.25.1_amd64.deb', size: 3_000_000, sha256: 'ab12' }, ...over,
});
const draw = (over: Partial<PcsTopic> = {}, rest: string[] = []) => renderArea(<PcsPage rest={rest} />, {
  topics: { pcs: topic(over) },
  act: (id) => (id === 'vpc.pc.invite' ? { line: 'vpc1.secretline', until: NOW + 86_400 }
    : id === 'vpc.bot.check' ? { id: 7, username: 'my_bot', name: 'Bot', webhook: null, same: true, started: true } : true),
});
const press = async (name: string | RegExp) => { await act(async () => { fireEvent.click(screen.getByRole('button', { name })); }); };

test('the list says how each PC is reached, and names the one that stands on the bot alone', async () => {
  draw();
  expect(screen.getByRole('button', { name: /this one · yours alone · version 2026-12-25\.1/ })).toBeTruthy();
  expect(screen.getByRole('button', { name: new RegExp(`${second.name}\\s*● connected · shared`) })).toBeTruthy();
  expect(screen.getByRole('button', { name: /attic\s*○ not reached since/ })).toBeTruthy();
  expect(within(screen.getByRole('region', { name: 'On this bot, without the app' })).getByRole('button', { name: 'Take off the list' })).toBeTruthy();
});

test('a joining that still goes on says until when; after a refusal only the reason stands there', () => {
  const joining = { name: 'attic', until: NOW + 3000 };
  const open = draw({ joining });
  expect(screen.getByRole('status').textContent).toMatch(/^This PC has not told attic yet that it is there\. It tries until .+\.$/);
  open.unmount();
  const refused = draw({ joining: { ...joining, error: 'attic said no: that invitation has been used.' } });
  expect(screen.getByRole('status').textContent).toBe('attic said no: that invitation has been used.');
  refused.unmount();
  const stillTries = { ...joining, tries: true, error: 'attic does not know this invitation.' };      // a reason alone does not end it
  draw({ joining: stillTries });
  expect(screen.getByRole('status').textContent).toMatch(/^attic does not know this invitation\. This PC tries until .+\.$/);
});

test('a PC that is off is taken off the list here, and he is told what is left', async () => {
  const { link } = draw();
  await press(/attic\s*○/);
  const sheet = screen.getByRole('dialog', { name: 'attic' });
  await act(async () => { fireEvent.click(within(sheet).getByRole('button', { name: 'Take off the list' })); });
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(screen.getByRole('heading', { name: 'attic is off the list' })).toBeTruthy());
  expect(toasts.get().map(({ text }) => text)).not.toContain('attic is off the list.');     // the title of the sheet says it
  expect(link.ran).toContainEqual(expect.objectContaining({ id: 'vpc.pc.forget', args: { host: 'attic.test' } }));
  expect(screen.getByText(`Taken off the list of ${first.name}. attic is off and does it by itself when it is on.`)).toBeTruthy();
  expect(screen.getByText('Does somebody else have that PC? Then give your bot a new token.')).toBeTruthy();
});

test('one that claims to be his alone is answered with no in words of its own', async () => {
  const { link } = draw({ peers: [peer({ claims_alone: true })] });
  await press('No');
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Keep attic as a PC that others use?' })).toBeTruthy());
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran).toContainEqual(expect.objectContaining({ id: 'vpc.pc.alone', args: { host: 'attic.test', yes: false } })));
});

test('an invitation stands behind dots, never in a message, and this device is noted as its maker', async () => {
  const { link } = draw({}, ['add']);
  await act(async () => { fireEvent.click(screen.getByRole('tab', { name: 'No' })); });
  await press('Make an invitation');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Show' })).toBeTruthy());
  expect(screen.queryByText('vpc1.secretline')).toBeNull();
  expect(toasts.get().map(({ text }) => text).join(' ')).not.toContain('secretline');
  expect(link.ran).toContainEqual(expect.objectContaining({ id: 'vpc.pc.invite', args: { bot: true, login: false } }));
  expect(Number(keep.getItem(INVITED))).toBe(NOW + 86_400);
  await press('Show');
  expect(screen.getByText('vpc1.secretline')).toBeTruthy();
});

test('an invitation that was used is not offered any more: no line, no Copy, nothing to cancel', async () => {
  const { link } = draw({}, ['add']);
  await act(async () => { fireEvent.click(screen.getByRole('tab', { name: 'No' })); });
  await press('Make an invitation');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Cancel the invitation' })).toBeTruthy());
  expect(toasts.get().map(({ text }) => text)).not.toContain('Invitation made.');         // the page shows it, and a line would lie over its next button
  await act(async () => { link.tell('pcs', topic({ peers: [peer({ name: 'shed', host: 'shed.test', since: NOW + 60 })] })); });
  expect(screen.getByText(/^Made at .*, used by shed\.$/)).toBeTruthy();
  expect(screen.queryByText(/Works once/)).toBeNull();
  for (const name of ['Show', 'Copy', 'Cancel the invitation']) expect(screen.queryByRole('button', { name })).toBeNull();
  expect(screen.getByRole('button', { name: 'Make a new one' })).toBeTruthy();
});

test('the sheet of another PC has its sign, and what is done in it is still asked of the PC of the page', async () => {
  const { link, links } = draw({ peers: [peer({ name: second.name, host: second.host, build: '2026-11-01.1' })] });
  await press(new RegExp(`${second.name}\\s*●`));
  const sheet = screen.getByRole('dialog', { name: second.name });
  expect(sheet.querySelector('header [data-shape]')!.getAttribute('data-shape')).toBe(second.shape);
  await press('Download the installer');
  expect(link.ran.map(({ id }) => id)).toContain('files.download');
  expect(links[second.name].ran).toEqual([]);
});

test('the warning about the token names the PC that would get it', async () => {
  draw({ peers: [peer({ name: second.name, host: second.host, shared: true })] }, ['add']);
  await act(async () => { fireEvent.click(screen.getByRole('tab', { name: 'Yes' })); });
  expect(screen.getByText(/^Whoever uses the new PC with your login.*A bot of its own for the new PC is safer/)).toBeTruthy();
});

test('a list that cannot be read is asked for again at a tap, and one trouble with the bot has one button', async () => {
  const { link } = renderArea(<PcsPage />, { topics: { pcs: new VpcError('failed', 'The list of PCs could not be read.') } });
  const read = vi.spyOn(link, 'readAnew');
  await press('Try again');
  expect(read).toHaveBeenCalledTimes(1);
  await act(async () => { link.tell('pcs', topic({ bot: { id: 7, username: 'my_bot', state: 'token', names: [], old: [] } })); });
  expect(screen.getAllByRole('button', { name: 'New token' })).toHaveLength(1);
});

test('the new PC shows up by itself and is opened after the page is loaded anew', async () => {
  keep.setItem(INVITED, String(NOW + 86_000));
  draw({ peers: [peer({ name: 'shed', host: 'shed.test', since: NOW })] }, ['add']);
  await act(async () => { fireEvent.click(screen.getByRole('tab', { name: 'No' })); });
  expect(screen.getByRole('status').textContent).toBe('shed joined.');
  expect(screen.getByRole('button', { name: 'Load again and open it' })).toBeTruthy();
});

test('a PC of his alone never takes the installer from a shared one', async () => {
  draw({ me: { name: first.name, host: first.host, shared: true, build: '2026-12-25.1' }, peers: [peer({})] }, ['add']);
  await act(async () => { fireEvent.click(screen.getByRole('tab', { name: 'No' })); });
  expect(screen.getByText(/Take this file from a PC that only you use/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Download the installer' })).toBeNull();
});

test('a PC whose list another one keeps sends him there', async () => {
  draw({ listing: 'attic.test' }, ['add']);
  expect(screen.getByText('attic lists all your PCs. Make the invitation there.')).toBeTruthy();
  expect(screen.queryByRole('tab')).toBeNull();
});

test('a new token is checked, ticked for the PCs of that bot but never a shared one, and sent sealed', async () => {
  const { link, links } = draw();
  await press('New token');
  fireEvent.change(screen.getByLabelText('Token of the bot'), { target: { value: '1:abc' } });
  await press('Check');
  await waitFor(() => expect(screen.getByText('✓ @my_bot, the same bot')).toBeTruthy());
  const ticks = screen.getAllByRole('checkbox') as HTMLInputElement[];
  expect(ticks.map((box) => box.checked)).toEqual([true, false, false]);
  expect(ticks[2].disabled).toBe(true);                        // not reached from this page: it keeps the old token
  // One filled button at a time: the next step.
  expect(['Check', 'Set it'].map((name) => screen.getByRole('button', { name }).getAttribute('data-kind'))).toEqual(['soft', 'primary']);
  await press('Set it');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(screen.getByText(`${first.name}: has the new token`)).toBeTruthy());
  expect(link.ran).toContainEqual(expect.objectContaining({ id: 'vpc.bot.set', secret: { token: '1:abc' } }));
  expect(links[second.name].ran.map(({ id }) => id)).not.toContain('vpc.bot.set');
});

test('a PC that has not said its bot yet, as just after a start, is not ticked beforehand', async () => {
  draw({ peers: [peer({ name: second.name, host: second.host, bot: { id: 7, username: null, state: 'none' } })] });
  await press('New token');
  fireEvent.change(screen.getByLabelText('Token of the bot'), { target: { value: '1:abc' } });
  await press('Check');
  await waitFor(() => expect(screen.getByText('✓ @my_bot, the same bot')).toBeTruthy());
  expect((screen.getAllByRole('checkbox') as HTMLInputElement[]).map((box) => box.checked)).toEqual([true, false]);
});

test('after the PC that listed the others was taken off, the page says so with its name', () => {
  draw({ peers: [], lost: 'mercy' });
  expect(screen.getByText('mercy listed your other PCs. Join them again: make an invitation here.')).toBeTruthy();
});

test('a web login that was set since the page connected is seen when the sheet for a new PC opens', async () => {
  const { link } = draw({}, ['add']);
  link.offer = vi.fn(async () => { link.set({ loginOffered: true }); });
  await act(async () => { fireEvent.click(screen.getByRole('tab', { name: 'No' })); });
  expect(screen.getByRole('switch', { name: 'Show it after my web login' })).toBeTruthy();
});

test('a typed token holds the page: a list that changes does not load it away, with the token half set', async () => {
  const others = holds.get();                                  // what an earlier test left held
  draw();
  await press('New token');
  expect(holds.get()).toBe(others);
  fireEvent.change(screen.getByLabelText('Token of the bot'), { target: { value: '1:abc' } });
  expect(holds.get()).toBe(others + 1);
  fireEvent.change(screen.getByLabelText('Token of the bot'), { target: { value: '' } });
  expect(holds.get()).toBe(others);
});

test('a bot that Telegram refuses is said on Home, where the chat cannot say it', async () => {
  renderApp([], { topics: { pcs: topic({ bot: { id: 7, username: 'my_bot', state: 'token', names: [], old: [] } }) } });
  await waitFor(() => expect(screen.getByRole('button', { name: /Telegram refuses your bot/ })).toBeTruthy());
  expect(screen.getByRole('button', { name: 'Your PCs' })).toBeTruthy();
});

test('a PC without a desktop says so where an address leads to its screen', async () => {
  renderApp([first.name, 'screen'], { caps: { gnome: false }, pages: ['overview'] });
  expect(screen.getByText(`${first.name} has no desktop.`)).toBeTruthy();
  expect(screen.getAllByRole('button', { name: 'Overview' }).length).toBeGreaterThan(1);       // the tab and the way on
});

test('two PCs with one letter carry the first two of their names', () => {
  const twin = `${first.name[0]}ango`;
  renderArea(<><PcBadge /><PcBadge pc={{ ...first, name: twin }} /></>, { more: [twin] });
  const signs = [...document.querySelectorAll('[aria-hidden][data-two]')].map((one) => one.textContent!.toLowerCase());
  expect(signs).toEqual([first.name.slice(0, 2), twin.slice(0, 2)]);
});

test('what the PC writes about joining and tokens has words of its own', () => {
  const line = (ev: string, detail: Record<string, unknown>) => auditText({ ev, detail } as never, new Map());
  expect(line('invite', { bot: true, login: false })).toMatchObject({ title: 'Invitation made', what: 'with the bot' });
  expect(line('pc_leave', { name: 'attic', host: 'attic.test', why: 'removed at that PC' })).toMatchObject({ title: 'A PC left', what: 'attic, removed at that PC' });
  expect(line('bot_token', { username: 'my_bot', same: true }).what).toBe('@my_bot, the same bot');
  expect(line('signout', { why: 'signed out', everywhere: false })).toMatchObject({ title: 'Signed out', what: 'signed out' });
});
