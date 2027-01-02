import { beforeEach, expect, onTestFinished, test, vi } from 'vitest';
import { utf8 } from '../lib/bytes.ts';
import { fakeNet, paired } from '../testing/fakeNet.ts';

beforeEach(() => { vi.unstubAllGlobals(); });

test('a passkey that unlocked is one this PC knows, without waiting for the next connection', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  await link.unlock({ pin: utf8('246813') });
  expect(link.get().methods).not.toContain('passkey');
  await link.unlock({ passkey: { id: 'a', client_data: 'b', auth_data: 'c', signature: 'd' } });
  expect(link.get().methods).toEqual(['pin', 'passkey']);
});

const MADE = { cred_id: 'a', spki: 'b', alg: -7, client_data: 'c', auth_data: 'd' };

test('a new passkey takes the PIN of the unlock along in a seal, because the PC asks for it (contracts 7)', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  await expect(link.root('passkey_register', MADE)).rejects.toMatchObject({ code: 'need_pin' });
  const { again } = await link.unlock({ pin: utf8('246813') }, true);
  expect(again!.fresh()).toBe(true);
  await again!.addPasskey(MADE);
  expect(net.pcs.mercy.ran.at(-1)).toMatchObject({ act: 'passkey_register', args: MADE, sealed: { pin: '246813' } });
  expect(JSON.stringify(net.pcs.mercy.heard)).not.toContain('246813');
  expect(link.get().methods).toEqual(['pin', 'passkey']);
});

test('the PIN that was taken along is good for nothing after another seal or on another connection, and says so', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const first = (await link.unlock({ pin: utf8('246813') }, true)).again!;
  await link.root('push.set', { kinds: [] }, { secret: { endpoint: 'x' } });       // as the page does by itself after an unlock
  expect(first.fresh()).toBe(false);
  await expect(first.addPasskey(MADE)).rejects.toBeTruthy();
  const second = (await link.unlock({ pin: utf8('246813') }, true)).again!;
  expect(second.fresh()).toBe(true);
  link.reopen();
  expect(second.fresh()).toBe(false);
  await vi.waitFor(() => expect(link.get().state).toBe('ready'));
  expect((await link.unlock({ passkey: { id: 'a', client_data: 'b', auth_data: 'c', signature: 'd' } }, true)).again).toBeUndefined();
});

test('a seal that is made while the PC checks the PIN counts too: the one that was taken along is the older one then', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const unlocking = link.unlock({ pin: utf8('246813') }, true);
  link.root('push.set', { kinds: [] }, { secret: { endpoint: 'x' } }).catch(() => {});
  const { again } = await unlocking;
  expect(again!.fresh()).toBe(false);
  await expect(again!.addPasskey(MADE)).rejects.toMatchObject({ code: 'bad_args' });
});

test('the PIN that was taken along counts for two minutes: a sheet that was left open asks for it again', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const { again } = await link.unlock({ pin: utf8('246813') }, true);
  const made = Date.now();
  const clock = vi.spyOn(Date, 'now');
  onTestFinished(() => clock.mockRestore());
  clock.mockReturnValue(made + 110_000);
  expect(again!.fresh()).toBe(true);
  clock.mockReturnValue(made + 121_000);
  expect(again!.fresh()).toBe(false);
});

test('after two minutes that PIN is no longer in the page, whatever its clock says', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  const { again } = await link.unlock({ pin: utf8('246813') }, true);
  vi.advanceTimersByTime(110_000);
  expect(again!.fresh()).toBe(true);
  vi.advanceTimersByTime(11_000);
  const clock = vi.spyOn(Date, 'now').mockReturnValue(0);           // as somebody at the console of the browser sets it
  onTestFinished(() => clock.mockRestore());
  const heard = net.pcs.mercy.heard.length;
  expect(again!.fresh()).toBe(false);
  await expect(again!.enrol()).rejects.toMatchObject({ code: 'bad_args' });
  await expect(again!.addPasskey(MADE)).rejects.toMatchObject({ code: 'bad_args' });
  expect(net.pcs.mercy.heard).toHaveLength(heard);
});

test('a lock takes that PIN out of the page: nothing of it is sent afterwards, and the page says what it is', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const { again } = await link.unlock({ pin: utf8('246813') }, true);
  net.pcs.mercy.lock('lock_all');
  await vi.waitFor(() => expect(link.get().unlocked).toBe(false));
  const heard = net.pcs.mercy.heard.length;
  expect(again!.fresh()).toBe(false);
  await expect(again!.enrol()).rejects.toMatchObject({ code: 'locked', msg: 'mercy is locked.' });
  await expect(again!.addPasskey(MADE)).rejects.toMatchObject({ code: 'locked', msg: 'mercy is locked.' });
  expect(net.pcs.mercy.heard).toHaveLength(heard);
  expect(link.get().methods).toEqual(['pin']);
});

test('a lock that comes when the browser may not even look any more is a lock as well', async () => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy');
  await link.connect();
  const { again } = await link.unlock({ pin: utf8('246813') }, true);
  net.pcs.mercy.lock('login');               // "Lock everything" too comes with this reason then (vpc/agent/session.py, lock)
  await vi.waitFor(() => expect(link.get()).toMatchObject({ state: 'locked', unlocked: false, unlockedUntil: null }));
  expect(again!.fresh()).toBe(false);
});

test.each(['idle', 'login'])('a lock (%s) takes the change bar out of a browser: a locked one does not hear that it is over', async (reason) => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy');
  await link.connect();
  await link.unlock({ pin: utf8('246813') });
  net.pcs.mercy.change({ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 900, state: 'pending' });
  await vi.waitFor(() => expect(link.get().changes).toHaveLength(1));
  net.pcs.mercy.lock(reason);
  await vi.waitFor(() => expect(link.get()).toMatchObject({ unlocked: false, changes: [] }));
});

test('a fingerprint that the PC refuses because its unlock ran out locks the page too', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const { again } = await link.unlock({ pin: utf8('246813') }, true);
  net.pcs.mercy.devices.forEach((device) => { device.until = null; });       // it has not told anybody yet
  await expect(again!.enrol()).rejects.toMatchObject({ code: 'locked' });
  expect(link.get()).toMatchObject({ unlocked: false, methods: ['pin'] });
});

test.each(['unlock', 'action'])('a window that knows only the PIN hears from the refusal that another one made a passkey (%s)', async (what) => {
  const net = await fakeNet({}, 'web');
  const link = await paired(net, 'mercy');
  await link.connect();
  expect(link.get().methods).toEqual(['pin']);
  net.pcs.mercy.devices.forEach((device) => { device.passkey = true; });
  const pin = { pin: utf8('246813') };
  await expect(what === 'unlock' ? link.unlock(pin) : link.root('power.reboot', { delay_min: 0 }, pin)).rejects.toMatchObject({ code: 'refused' });
  expect(link.get().methods).toEqual(['passkey']);
});
