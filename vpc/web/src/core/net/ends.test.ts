import { beforeEach, expect, test, vi } from 'vitest';
import { utf8 } from '../lib/bytes.ts';
import { fakeNet, paired, type FakeNet } from '../testing/fakeNet.ts';
import type { LinkEvent } from '../types/link.ts';
import type { PcLink } from './link.ts';

const until = (link: PcLink, state: string) => vi.waitFor(() => expect(link.get().state).toBe(state), { timeout: 3000, interval: 5 });
const back = () => window.dispatchEvent(new Event('online'));
const PIN = '246813';
const job = { id: 'j1', kind: 'svc.start', title: 'Start cups', state: 'running' as const, progress: null, line: 'reading /home/x/secret.txt', started: 0, root: false };
const change = { id: 'c1', kind: 'rev' as const, what: 'DNS', net: false, seconds_left: 60, keep_act: 'change.keep', state: 'pending' as const };

beforeEach(() => { vi.unstubAllGlobals(); });

/** The PC says it, and closes the connection, as vpc/agent/session.py does for `revoked` and `off`. */
function end(net: FakeNet, reason: string): void {
  net.pcs.mercy.send({ t: 'locked', reason });
  net.pcs.mercy.drop(4001);
}

test('a closed door for browsers, which the PC calls revoked, takes no key away', async () => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy');
  await link.connect();
  end(net, 'revoked');
  await until(link, 'offline');
  back();
  await until(link, 'ready');
  expect(await net.keyring.pairing(link.pc.host)).not.toBeNull();
});

test('a device that was removed learns it at its next login, and only then throws its key away', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  net.pcs.mercy.devices.clear();
  end(net, 'revoked');
  await until(link, 'offline');
  back();
  await until(link, 'unpaired');
  expect(link.get().refusal?.code).toBe('unknown_device');
  await vi.waitFor(async () => expect(await net.keyring.pairing(link.pc.host)).toBeNull());
});

test('a PC that was turned off is one that does not answer, not one that never knew this device', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  const events: LinkEvent[] = [];
  link.on((event) => events.push(event));
  await link.connect();
  net.pcs.mercy.online = false;
  end(net, 'off');
  await until(link, 'offline');
  expect(link.get().refusal).toBeNull();
  expect(events).toEqual([]);                    // and no sheet asks for a PIN that could not be typed
  net.pcs.mercy.online = true;
  back();
  await until(link, 'ready');
});

test('a door for browsers that was closed is tried again when he comes back', async () => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy');
  await link.connect();
  net.pcs.mercy.send({ t: 'refused', code: 'door_closed', msg: 'The door for browsers is closed.' });
  await until(link, 'unpaired');
  back();
  await until(link, 'ready');
});

test.each(['tg', 'web'] as const)('a lock takes jobs and questions off the screen, and in a browser the changes too (%s)', async (door) => {
  const net = await fakeNet({}, door);
  const link = await paired(net, 'mercy');
  await link.connect();
  net.pcs.mercy.send({ t: 'job', job });
  net.pcs.mercy.send({ t: 'ask', ask: { id: 'a1', kind: 'confirm', device: 'AA', name: 'Headset', value: '482911' } });
  net.pcs.mercy.change(change);
  await vi.waitFor(() => expect(link.get()).toMatchObject({ jobs: [job], ask: { id: 'a1' }, changes: [{ id: 'c1' }] }));
  net.pcs.mercy.lock('idle');
  await vi.waitFor(() => expect(link.get()).toMatchObject({ unlocked: false, jobs: [], ask: null }));
  expect(link.get().changes.map(({ id }) => id)).toEqual(door === 'tg' ? ['c1'] : []);
});

test('an unlock in another window of this device opens this one too, and asks again for what is on view', async () => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy', false);
  await link.connect();
  expect(link.get().state).toBe('locked');
  const subs = () => net.pcs.mercy.heard.filter((message) => message.t === 'sub' && message.topic === 'live').length;
  link.topic('live').subscribe(() => {});
  await vi.waitFor(() => expect(subs()).toBe(1));
  net.pcs.mercy.devices.forEach((device) => { device.until = Date.now() / 1000 + 600; });
  net.pcs.mercy.send({ t: 'prefs', prefs: {} });
  await vi.waitFor(() => expect(link.get()).toMatchObject({ state: 'ready', unlocked: true, unlockedUntil: expect.any(Number) }));
  await vi.waitFor(() => expect(subs()).toBe(2));
});

test('a window that another one has unlocked signs with an epoch of its own, and locks itself when that unlock ends, also away from its PC', async () => {
  const net = await fakeNet({}, 'web');
  const other = await paired(net, 'mercy', false);
  await other.connect();
  const link = net.link('mercy');
  await link.connect();
  await other.unlock({ pin: utf8(PIN) });
  net.pcs.mercy.lock('idle');                                     // every session gets a new epoch
  await vi.waitFor(() => expect([other.get().unlocked, link.get().unlocked]).toEqual([false, false]));
  const events: LinkEvent[] = [];
  link.on((event) => events.push(event));
  await other.unlock({ pin: utf8(PIN) });
  net.pcs.mercy.send({ t: 'prefs', prefs: {} });                  // as vpc/agent/session.py tells every session of the device
  await vi.waitFor(() => expect(link.get()).toMatchObject({ state: 'ready', unlocked: true }));
  await expect(link.root('push.get', {})).resolves.toBeDefined();   // what the page asks first after each unlock
  expect([events, link.get().unlocked, other.get().unlocked]).toEqual([[], true, true]);

  net.pcs.mercy.online = false;
  net.pcs.mercy.drop();
  await until(link, 'offline');
  vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 5 * 3600_000);
  back();
  await vi.waitFor(() => expect(link.get().unlocked).toBe(false));
  vi.restoreAllMocks();
});

test('a page that takes the PC for open learns from a refused topic that it is locked, as from a refused call, and asks once more, not for ever', async () => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy');
  await link.connect();
  expect(link.get().unlocked).toBe(true);
  net.pcs.mercy.devices.forEach((device) => { device.until = 0; });       // it ended there, and the word of it was lost
  const live = link.topic('live');
  live.subscribe(() => {});
  await vi.waitFor(() => expect(link.get()).toMatchObject({ unlocked: false, unlockedUntil: null }));
  await vi.waitFor(() => expect(live.get().error?.code).toBe('locked'));
  expect(net.pcs.mercy.heard.filter((message) => message.t === 'sub' && message.topic === 'live')).toHaveLength(2);
});

test('an unlock of this window is not taken for one of another: what is on view is asked for once', async () => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy', false);
  await link.connect();
  const live = link.topic('live');
  live.subscribe(() => {});
  await link.unlock({ pin: utf8(PIN) });
  expect(link.get().unlockedUntil).not.toBeNull();
  await vi.waitFor(() => expect(live.get().stale).toBe(false));
  expect(net.pcs.mercy.heard.filter((message) => message.t === 'sub' && message.topic === 'live')).toHaveLength(2);   // refused while locked, then taken
});
