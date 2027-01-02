import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { APP_NAME } from '../name.ts';
import { VpcError } from '../net/error.ts';
import { currentPath, replace } from '../state/nav.ts';
import { holdToConfirm, renderApp, sayYes, typePin } from '../testing.tsx';
import { topics } from '../testing/fixtures.ts';
import type { DeviceRow } from '../types/devices.ts';
import type { LiveChange } from '../types/wire.ts';

const now = () => Math.round(Date.now() / 1000);
const click = (element: HTMLElement) => act(async () => { fireEvent.click(element); });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
/** Its column on Home. */
const card = (name: string) => screen.getByText(name, { selector: 'b' }).closest('[data-pc]') as HTMLElement;
const device = (over: Partial<DeviceRow> = {}): DeviceRow => ({
  id: 'd1', label: 'Ajay\'s phone', door: 'tg', phone: true, origin: 'https://pc.docketrun.in', browser: null, last_used: now(), this: true, ...over,
});
const change = (over: Partial<LiveChange>): LiveChange => ({ id: 'c', kind: 'count', what: 'Restart', net: false, seconds_left: 8, state: 'pending', endsAt: Date.now() + 8000, ...over });

afterEach(() => replace([]));

// --- Home

test('an offline PC keeps its last figures with their age, and is switched on only through one that can', async () => {
  const { links } = renderApp([], { topics: topics(false) });
  await act(async () => { links.girni.tell('live', new VpcError('offline', '')); links.girni.set({ state: 'offline', offlineSince: Date.now(), lastSeen: Date.now() }); });
  expect(within(card('girni')).getByText(/^Last seen at \d\d:\d\d\. Trying again\.$/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Screen of girni' })).toBeNull();
  expect(within(screen.getByRole('table')).getByText(/^girni at \d\d:\d\d$/)).toBeTruthy();
  expect(within(screen.getByRole('table')).getAllByText('12 %')).toHaveLength(2);
  await click(within(card('girni')).getByRole('button', { name: 'Switch on' }));
  await sayYes();
  await waitFor(() => expect(links.mercy.ran).toContainEqual(expect.objectContaining({ id: 'power.wake', args: { name: 'girni' } })));
  expect(await within(card('girni')).findByText(/^Signal sent, waiting for girni · (3:00|2:59)$/)).toBeTruthy();
  expect(links.girni.ran).toEqual([]);
});

test('mercy cannot be started from here, nor girni when no other PC names it', async () => {
  const { links } = renderApp([], { caps: { wake: false } });
  await act(async () => { links.mercy.set({ state: 'offline' }); links.girni.set({ state: 'offline' }); });
  expect(screen.getByText('mercy cannot be started from here.')).toBeTruthy();
  expect(screen.getByText('girni cannot be started from here.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Switch on' })).toBeNull();
});

test('a PC that this device never knew is offered, or, when it does not answer, only named', async () => {
  const { links } = renderApp([]);
  await act(async () => { links.girni.set({ state: 'unpaired' }); });
  expect(await screen.findByRole('button', { name: 'Connect girni' })).toBeTruthy();
  await act(async () => replace(['mercy', 'overview']));
  links.girni.probe = async () => false;
  await act(async () => replace([]));
  expect(await screen.findByText('Not set up yet, or off.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Connect girni' })).toBeNull();
  // The same sentence once more would look as if nothing had been asked.
  await click(button('Look again'));
  expect(await screen.findByText('girni still does not answer.')).toBeTruthy();
});

test('Home says that no phone knows girni\'s own page once its devices were read, and leads to where that is done', async () => {
  const { links } = renderApp([], { topics: { devices: { rows: [device()], browser_door: true } } });
  await click(await screen.findByRole('button', { name: 'Not ready for when mercy is offgirni' }));
  expect(currentPath()).toEqual(['girni', 'settings', 'paired']);
  await act(async () => replace([]));
  expect(screen.getAllByText(/Not ready/)).toHaveLength(1);
  await act(async () => links.girni.tell('devices', { rows: [device(), device({ id: 'd2', origin: 'https://pc-girni.docketrun.in' })], browser_door: true }));
  expect(screen.queryByText(/Not ready/)).toBeNull();
});

test('before the unlock nothing is said about girni\'s own page', () => {
  renderApp([], { unlocked: false, topics: { devices: { rows: [device()], browser_door: true } } });
  expect(screen.queryByText(/Not ready/)).toBeNull();
});

test('the page that girni delivers shows girni alone and the way to mercy', () => {
  renderApp([], { page: 'girni', pc: 'girni' });
  expect(screen.getByText('mercy: open pc.docketrun.in')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Unlock mercy' })).toBeNull();
});

test('a browser shows nothing of a PC before the unlock', async () => {
  const { links } = renderApp([], { topics: topics(false) });
  await act(async () => links.mercy.set({ state: 'locked', unlocked: false }));
  expect(within(screen.getByRole('table')).queryByText('mercy')).toBeNull();
  await click(button('Unlock mercy'));
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
});

// --- what comes by itself, on every page

test('a planned restart stands there with Cancel on every page, also when the app was opened after it', async () => {
  const { link } = renderApp(['mercy', 'settings']);
  await act(async () => link.set({ changes: [change({ undo_act: 'power.cancel' })] }));
  expect(screen.getByText(/^Restarting mercy in [78] s$/)).toBeTruthy();
  await click(button('Cancel'));
  expect(link.ran.at(-1)).toMatchObject({ id: 'power.cancel', args: {}, signed: true });
  await act(async () => link.set({ changes: [change({ undo_act: 'power.cancel', endsAt: Date.now() + 900_000 })] }));
  expect(screen.getByText(/^mercy restarts at \d\d:\d\d$/)).toBeTruthy();
});

test('two PCs may wait at once, and each can be answered', async () => {
  const { links } = renderApp([]);
  await act(async () => { links.girni.set({ changes: [change({ undo_act: 'power.cancel' })] }); links.mercy.set({ changes: [change({ kind: 'rev', what: 'DNS', keep_act: 'change.keep', endsAt: Date.now() + 40_000 })] }); });
  expect(button('Keep on mercy')).toBeTruthy();
  await click(button('Cancel'));
  expect(links.girni.ran).toMatchObject([{ id: 'power.cancel' }]);
  await click(button('Go back'));
  expect(links.mercy.ran.at(-1)).toMatchObject({ id: 'change.undo', args: { id: 'c' }, signed: false });
});

test('a question of the PC opens on any page, is answered once and goes when the PC takes it back', async () => {
  const { link } = renderApp(['mercy', 'settings']);
  await act(async () => link.set({ ask: { id: 'a1', kind: 'confirm', device: 'AA', name: '<img src=x onerror=alert(1)>', value: '482911' } }));
  expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeTruthy();
  expect(document.querySelector('img')).toBeNull();
  await click(button('Yes'));
  expect(link.ran).toMatchObject([{ id: 'bt.answer', args: { ask: 'a1', ok: true } }]);
  expect(screen.queryByText('482911')).toBeNull();
  await act(async () => link.set({ ask: { id: 'a2', kind: 'pin', device: 'AA', name: 'Headset' } }));
  fireEvent.change(screen.getByLabelText('PIN of the device'), { target: { value: '0000' } });
  await click(button('Pair'));
  expect(link.ran.at(-1)).toMatchObject({ args: { ask: 'a2', ok: true, value: '0000' } });
});

test('when the PC locks, its sheet comes over the page that is on view, and not over Home', async () => {
  const { links } = renderApp(['mercy', 'settings']);
  await act(async () => { links.mercy.set({ unlocked: false }); links.mercy.emit({ type: 'locked', reason: 'idle' }); links.girni.emit({ type: 'locked', reason: 'idle' }); });
  expect(await screen.findByText('The PIN of mercy')).toBeTruthy();
  expect(screen.queryByText('The PIN of girni')).toBeNull();
});

test('the list of the settings of a PC that does not answer says so, and from when its values are', async () => {
  const { link } = renderApp(['mercy', 'settings']);
  await act(async () => link.set({ state: 'offline', lastSeen: Date.now() }));
  expect(screen.getByText(/^mercy does not answer since \d\d:\d\d$/)).toBeTruthy();
});

// --- Paired devices, Activity, This app

test('Paired devices names each with its door, renames and removes it', async () => {
  const { link } = renderApp(['mercy', 'settings', 'paired'], {
    topics: { devices: { rows: [device(), device({ id: 'd2', label: 'Chrome on Windows', door: 'web', phone: false, browser: 'Chrome on Windows', this: false, last_used: now() - 7200 })], browser_door: true } },
  });
  expect(screen.getByText('2 devices control mercy')).toBeTruthy();
  expect(screen.getByText('Browser, computer · used 2 h ago')).toBeTruthy();
  await click(button('More for Chrome on Windows'));
  await click(button('Remove'));
  await sayYes();
  await waitFor(() => expect(link.ran.at(-1)).toMatchObject({ id: 'vpc.devices.remove', args: { device: 'd2' } }));
});

test('Lock everything needs no unlock and reaches every PC', async () => {
  const { links } = renderApp(['mercy', 'settings', 'paired'], { unlocked: false });
  await waitFor(() => expect(screen.getByText('The PIN of mercy')).toBeTruthy());
  await click(button('Close'));
  await click(button(/^Lock everything/));
  expect(await screen.findByText('Lock everything on mercy and girni?')).toBeTruthy();
  await sayYes();
  await waitFor(() => expect(links.girni.ran).toMatchObject([{ id: 'vpc.lock_all', signed: true }]));
  expect(links.mercy.ran).toMatchObject([{ id: 'vpc.lock_all' }]);
});

test('a code is shown as letters and as a QR code, and never without a proof', async () => {
  const { link } = renderApp(['mercy', 'settings', 'paired'], {
    topics: { devices: { rows: [device()], browser_door: true } }, act: (id) => (id === 'vpc.pair.code' ? { code: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', expires: now() + 300 } : true),
  });
  await click(button(/^Add a device/));
  await click(button('Show code'));
  await holdToConfirm();
  expect(link.ran).toEqual([]);
  await typePin();
  expect(await screen.findByText('ABCD EFGH IJKL MNOP QRST UVWX YZ')).toBeTruthy();
  expect(screen.getByRole('img', { name: 'The code as a QR code' })).toBeTruthy();
});

test('a number that fits no browser says what that means', async () => {
  const { link } = renderApp(['mercy', 'settings', 'paired', 'approve'], { act: () => { throw new VpcError('not_found', ''); } });
  expect((button('Allow') as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('The number that the browser shows'), { target: { value: '5456 7992x' } });
  await click(button('Allow'));
  expect(await screen.findByText('Let the browser showing 5456 7992 control mercy?')).toBeTruthy();
  await holdToConfirm();
  await typePin();
  expect(await screen.findByText('No browser shows this number. If you typed it correctly, somebody is in between: close that page.')).toBeTruthy();
  expect(link.ran).toMatchObject([{ id: 'vpc.web.approve', args: { number: '5456 7992' } }]);
});

test('Activity tells actions by their title and everything else in words, with jobs above that can be stopped', async () => {
  const rows = [
    { seq: 9, ts: now(), device: 'd1', label: 'Ajay\'s phone', ev: 'act', detail: { act: 'net.dns.set', args: { auto: false, dns: ['1.1.1.1'] } } },
    { seq: 8, ts: now(), device: 'd1', label: 'Ajay\'s phone', ev: 'act_fail', detail: { act: 'svc.system', args: { unit: '<b>x</b>', op: 'stop' }, code: 'refused' } },
    { seq: 7, ts: now() - 200_000, device: null, label: null, ev: 'change_reverted', detail: { what: 'DNS' } },
  ];
  const { link } = renderApp(['mercy', 'settings', 'activity'], {
    act: (id, args) => (id === 'vpc.audit' ? { rows: args.before ? [{ ...rows[2], seq: 1, ev: 'start', detail: {} }] : rows, more: !args.before } : true),
    topics: { jobs: { rows: [{ id: 'j1', title: 'Upgrade 3 packages', kind: 'pkg.apt.upgrade', state: 'running', progress: 0.4, line: 'Unpacking', started: now(), root: true }] } },
  });
  expect(await screen.findByText('Set the DNS servers')).toBeTruthy();
  expect(screen.getByText('auto off, 1.1.1.1 · Ajay\'s phone')).toBeTruthy();
  expect(screen.getByText('<b>x</b>, stop · refused · Ajay\'s phone')).toBeTruthy();
  expect(screen.getByText('Change went back')).toBeTruthy();
  await click(button('Show earlier'));
  expect(link.ran.at(-1)).toMatchObject({ id: 'vpc.audit', args: { limit: 100, before: 7 } });
  expect(await screen.findByText(`${APP_NAME} started`)).toBeTruthy();
  await click(button('Cancel'));
  expect(await screen.findByText('Stop Upgrade 3 packages on mercy?')).toBeTruthy();
});

test('the sentence about the certificate stands only for a PC whose entry is missing', async () => {
  const { links } = renderApp(['mercy', 'settings', 'app']);
  expect(screen.queryByText(/the DNS entry that stops this server/)).toBeNull();
  const ready = links.girni.get().ready!;
  await act(async () => links.girni.set({ ready: { ...ready, pc: { ...ready.pc, caa: false } } }));
  expect(screen.getByText(/^But for girni the DNS entry/)).toBeTruthy();
  expect(screen.queryByText(/^But for mercy/)).toBeNull();
});

test('turning mercy off says that the page goes along, and that his phone has no other', async () => {
  renderApp(['mercy', 'settings', 'app'], { topics: { devices: { rows: [device()], browser_door: true } } });
  await click(button(new RegExp(`^Turn off ${APP_NAME}`)));
  expect(await screen.findByText(/This page goes with it: girni then opens only at pc-girni\.docketrun\.in, to which the chat's buttons lead\. Your phone is not connected there yet\.$/)).toBeTruthy();
});

test('changing the PIN: the new one twice, then the old one, in one sealed action', async () => {
  const { link } = renderApp(['mercy', 'settings', 'app']);
  await click(button('Change the PIN'));
  await typePin('123456');
  expect(await screen.findByText('Not a straight run like 123456.')).toBeTruthy();
  await typePin('975310');
  expect(await screen.findByText('Type it once more.')).toBeTruthy();
  await typePin('975310');
  await holdToConfirm();
  await typePin();
  await waitFor(() => expect(link.ran).toMatchObject([{ id: 'auth.pin.change', signed: true }]));
});

test('a page that the PC cannot have says why, and one that does not exist leads home', async () => {
  const icon = () => null;
  const areas = [{ id: 'wifi', tab: 'settings' as const, group: 'network' as const, title: 'Wi-Fi', icon, order: 1, needs: ['wifi'], Page: () => <p>networks</p> }];
  const view = renderApp(['girni', 'settings', 'wifi'], { pc: 'girni', areas });
  expect(screen.getByText('girni has no Wi-Fi card.')).toBeTruthy();
  expect(screen.queryByText('networks')).toBeNull();
  await act(async () => replace(['mercy', 'settings', 'wifi']));
  expect(screen.getByText('networks')).toBeTruthy();
  view.unmount();
  renderApp(['mercy', 'settings', 'nothing'], { areas });
  await click(button('Your PCs'));
  expect(currentPath()).toEqual([]);
});
