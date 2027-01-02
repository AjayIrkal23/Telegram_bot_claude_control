import { beforeEach, expect, test, vi } from 'vitest';
import { b64u, utf8 } from '../lib/bytes.ts';
import { fakeNet, paired } from '../testing/fakeNet.ts';
import { makeDeviceKey } from '../lib/crypto.ts';
import type { PcLink } from './link.ts';
import { Passes, wirePasses } from './pass.ts';

const PASSWORD = 'correct horse battery staple';
const web = { user: 'ajay', password: PASSWORD };
const until = (check: () => void) => vi.waitFor(check, { timeout: 3000, interval: 10 });

/** A browser at mercy's page, where a name and a password are set and mercy shows girni. */
async function browser(first?: 'phone' | 'pin') {
  const net = await fakeNet({ mercy: { web: { ...web, first } } }, 'web');
  const [mercy, girni] = [net.link('mercy'), net.link('girni')];
  wirePasses([mercy, girni], 'mercy', net.keyring);
  net.pcs.mercy.login.shows.set(girni.pc.host, b64u(net.pcs.girni.root.pub));
  net.pcs.girni.login.trusts = net.pcs.mercy.login;
  await Promise.all([mercy.connect(), girni.connect()]);
  return { net, mercy, girni };
}

beforeEach(() => { vi.unstubAllGlobals(); });

test('the greeting says that a password is set here; nothing is sent to learn it', async () => {
  const { net, mercy } = await browser();
  expect(mercy.get()).toMatchObject({ state: 'unpaired', loginOffered: false });
  await mercy.offer();
  expect(mercy.get().loginOffered).toBe(true);
  expect(net.pcs.mercy.heard).toEqual([]);
});

test('signs in with the name and the password, sealed for this socket: the browser looks and does not control', async () => {
  const { net, mercy } = await browser();
  await mercy.signIn('ajay', PASSWORD, true);
  expect(mercy.get()).toMatchObject({ state: 'ready', unlocked: false, control: false, first: 'phone', temp: false, loginOffered: true });
  expect(mercy.get().lookUntil).toBeGreaterThan(Date.now() / 1000 + 86400);
  expect((await net.keyring.pairing(mercy.pc.host))?.rootPub).toEqual(net.pcs.mercy.root.pub);
  expect(JSON.stringify(net.pcs.mercy.heard)).not.toContain(PASSWORD);
  await expect(mercy.request('vpc.prefs.set', { key: 'haptics', value: 'false' })).rejects.toMatchObject({ code: 'need_phone' });
  const live = mercy.topic('live');
  live.subscribe(() => {});
  await until(() => expect(live.get().data).not.toBeNull());      // it may look without a PIN
});

test('a wrong password says what the PC says, and nothing is kept', async () => {
  const { net, mercy } = await browser();
  await expect(mercy.signIn('ajay', 'something else entirely', true)).rejects.toMatchObject({ code: 'wrong_login', msg: 'Name or password is wrong.' });
  expect(await net.keyring.pairing(mercy.pc.host)).toBeNull();
  expect(await net.store.get(`pc:${mercy.pc.host}`)).toBeUndefined();
});

test('"only for today" leaves no key and no PC in the browser', async () => {
  const { net, mercy, girni } = await browser();
  await mercy.signIn('ajay', PASSWORD, false);
  await until(() => expect(girni.get().state).toBe('ready'));
  expect(mercy.get().temp).toBe(true);
  expect(await net.store.get('device')).toBeUndefined();
  for (const pc of [mercy.pc, girni.pc]) expect(await net.store.get(`pc:${pc.host}`)).toBeUndefined();
});

test('the first control of an "only for today" browser keeps nothing, whatever the sheet of the number says', async () => {
  const { net, mercy } = await browser();
  await mercy.signIn('ajay', PASSWORD, false);
  await mercy.askByNumber({ browser: 'chrome', os: 'windows', own: true });
  expect(mercy.get().number).toMatchObject({ own: false });
  await net.pcs.mercy.waiting!.answer(true);
  await until(() => expect(mercy.get()).toMatchObject({ control: true, number: null }));
  expect(mercy.get().guest).toBe(true);
  expect(await net.store.get(`pc:${mercy.pc.host}`)).toBeUndefined();
});

test('the other PC lets it look with a pass of the PC that signed it in, without ever seeing the password', async () => {
  const { net, mercy, girni } = await browser();
  expect(girni.get().state).toBe('unpaired');
  await mercy.signIn('ajay', PASSWORD, true);
  await until(() => expect(girni.get()).toMatchObject({ state: 'ready', unlocked: false, control: false }));
  expect(girni.get().lookUntil).toBeGreaterThan(Date.now() / 1000);
  const auth = net.pcs.girni.heard.at(-1)!;
  expect(auth).toMatchObject({ t: 'auth', pub: expect.any(String), pass: expect.any(String) });
  expect((await net.keyring.pairing(girni.pc.host))?.rootPub).toEqual(net.pcs.girni.root.pub);
  expect(JSON.stringify(net.pcs.girni.heard)).not.toContain(PASSWORD);
});

test('a PC that is not shown says so, and nothing is sent to it', async () => {
  const { net, mercy, girni } = await browser();
  net.pcs.mercy.login.shows.clear();
  await mercy.signIn('ajay', PASSWORD, true);
  await until(() => expect(girni.get().refusal?.code).toBe('not_shown'));
  expect(net.pcs.girni.heard).toEqual([]);
});

test('another key than the one the pass names gets no login and no PIN', async () => {
  const { net, mercy, girni } = await browser();
  net.pcs.mercy.login.shows.set(girni.pc.host, b64u((await makeDeviceKey()).pub));
  await mercy.signIn('ajay', PASSWORD, true);
  await until(() => expect(girni.get().refusal?.code).toBe('key_changed'));
  expect(await net.keyring.pairing(girni.pc.host)).toBeNull();
});

test('when looking ends the page is forgotten: a new pass at the other PC, the login at this one', async () => {
  const { net, mercy, girni } = await browser();
  await mercy.signIn('ajay', PASSWORD, true);
  await until(() => expect(girni.get().state).toBe('ready'));
  const asked = () => net.pcs.mercy.heard.filter(({ t }) => t === 'login_pass').length;
  const before = asked();
  net.pcs.girni.endLooking();
  await until(() => expect(asked()).toBeGreaterThan(before));
  const live = mercy.topic('live');
  live.subscribe(() => {});
  await until(() => expect(live.get().data).not.toBeNull());
  net.pcs.mercy.endLooking();
  await until(() => expect(mercy.get().lookUntil).toBeNull());
  expect(mercy.get().state).toBe('locked');                       // nothing to show without the unlock
  await until(() => expect(live.get().data).toBeNull());          // every figure goes
});

test('when the unlock ends, a browser that may still look goes on showing the figures, as inside Telegram', async () => {
  const { net, mercy } = await browser('pin');
  await mercy.signIn('ajay', PASSWORD, true);
  await mercy.unlock({ pin: utf8('246813') });
  net.pcs.mercy.lock('idle');
  await until(() => expect(mercy.get().unlocked).toBe(false));
  expect(mercy.get().state).toBe('ready');
});

test('a pass is renewed on the socket that runs, ten minutes before it ends', async () => {
  vi.useFakeTimers();
  const send = vi.fn().mockResolvedValue({ look_until: Date.now() / 1000 + 3600 });
  const looks = vi.fn();
  const passes = new Passes(send, looks);
  passes.source = async () => ({ pass: 'new', root_pub: '', until: 0, own: true, key: await Promise.resolve({} as never) });
  passes.renewAt(Date.now() / 1000 + 10 * 60 + 100);
  await vi.advanceTimersByTimeAsync(99_000);
  expect(send).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(2000);
  expect(send).toHaveBeenCalledWith('new');
  expect(looks).toHaveBeenCalled();
  passes.stop();
  vi.useRealTimers();
});

test('a look of thirty days is waited for in parts: the browser fires at once for a wait of more than 2^31 ms', async () => {
  vi.useFakeTimers();
  const month = 30 * 86_400;
  const send = vi.fn().mockResolvedValue({ look_until: Date.now() / 1000 + 2 * month });
  const passes = new Passes(send, vi.fn());
  passes.source = async () => ({ pass: 'new', root_pub: '', until: 0, own: true, key: {} as never });
  passes.renewAt(Date.now() / 1000 + month);
  await vi.advanceTimersByTimeAsync((month - 10 * 60) * 1000 - 1000);
  expect(send).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(2000);
  expect(send).toHaveBeenCalledTimes(1);
  passes.stop();
  vi.useRealTimers();
});

test('a link that has hung up asks for no more passes, also when a renewal was on its way', async () => {
  vi.useFakeTimers();
  let fail: (error: Error) => void = () => {};
  const send = vi.fn(() => new Promise<{ look_until: number }>((_, reject) => { fail = reject; }));
  const source = vi.fn(async () => ({ pass: 'new', root_pub: '', until: 0, own: true, key: {} as never }));
  const passes = new Passes(send, vi.fn());
  passes.source = source;
  const renewal = passes.renew();
  await vi.advanceTimersByTimeAsync(0);
  passes.stop();                                                  // the link hangs up; what still waits is refused after that
  fail(new Error('offline'));
  await renewal;
  await vi.advanceTimersByTimeAsync(10 * 60_000);
  expect(source).toHaveBeenCalledTimes(1);
  vi.useRealTimers();
});

async function broken(remembers = 600) {
  const net = await fakeNet();
  const link: PcLink = await paired(net, 'mercy');
  net.pcs.mercy.remembers = remembers;
  await link.connect();
  return { net, link, save: () => link.request('vpc.prefs.set', { key: 'haptics', value: 'false' }) };
}

test('an answer that got lost is asked for after the next login, and the tap is not sent again', async () => {
  const { net, link, save } = await broken();
  net.pcs.mercy.options.acts = { 'vpc.prefs.set': (_: unknown, pc: { drop: () => void }) => { pc.drop(); return { saved: 1 }; } };
  await expect(save()).resolves.toEqual({ saved: 1 });
  expect(net.pcs.mercy.ran.filter(({ act }) => act === 'vpc.prefs.set')).toHaveLength(1);
  expect(net.pcs.mercy.heard.filter(({ t }) => t === 'answer')).toHaveLength(1);
  expect(link.get().state).toBe('ready');
}, 10_000);

test('a tap that never arrived was not done; one that the PC cannot remember is not known', async () => {
  const { net, save } = await broken();
  net.pcs.mercy.loses = true;
  await expect(save()).rejects.toMatchObject({ code: 'not_done' });
  net.pcs.mercy.remembers = 2;            // the PC started a moment ago
  net.pcs.mercy.loses = true;
  await expect(save()).rejects.toMatchObject({ code: 'unknown_end' });
  expect(net.pcs.mercy.ran).toEqual([]);
}, 20_000);
