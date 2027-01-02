import { beforeEach, expect, test, vi } from 'vitest';
import { b64u, groupCode, utf8 } from '../lib/bytes.ts';
import { fakeNet, paired, tamper } from '../testing/fakeNet.ts';
import { makeRootKey } from '../testing/fakeKeys.ts';
import type { LinkEvent } from '../types/link.ts';
import { Keyring } from './keyring.ts';
import type { PcLink } from './link.ts';

const until = (link: PcLink, state: string) => vi.waitFor(() => expect(link.get().state).toBe(state), { timeout: 3000, interval: 5 });
const code = (bytes: Uint8Array) => {
  const bits = [...bytes].map((byte) => byte.toString(2).padStart(8, '0')).join('').padEnd(130, '0');
  return groupCode(bits.match(/.{5}/g)!.map((five) => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'[parseInt(five, 2)]).join(''));
};
const SECRET = Uint8Array.from({ length: 16 }, (_, i) => i * 7 + 1);
const change = { id: 'c1', kind: 'rev' as const, what: 'DNS', net: true, seconds_left: 60, keep_act: 'change.keep_root' };

beforeEach(() => { vi.unstubAllGlobals(); });

test('a PC that does not know this device is not even called', async () => {
  const net = await fakeNet();
  const link = net.link('mercy');
  await link.connect();
  expect(link.get()).toMatchObject({ state: 'unpaired', refusal: null });
  expect(net.opened).toEqual([]);
});

test('pairs with a code, pins the key of the PC and unlocks with the PIN on the same socket', async () => {
  const net = await fakeNet({ mercy: { code: SECRET } });
  const link = net.link('mercy');
  await link.connect();
  await link.pair(code(SECRET), 'Ajay\'s phone');
  expect(link.get()).toMatchObject({ state: 'ready', unlocked: false, methods: ['pin'] });
  expect(net.opened).toHaveLength(1);
  await link.unlock({ pin: utf8('246813') });
  expect(link.get().unlocked).toBe(true);
  expect(await link.request('settings.index', {})).toHaveLength(10);
  expect((await net.keyring.pairing(link.pc.host))?.rootPub).toEqual(net.pcs.mercy.root.pub);
  expect(net.pcs.mercy.heard[0].init_data).toBe('signed-by-telegram');
});

test('a long name of this device is cut between two characters, never through one', async () => {
  const net = await fakeNet({ mercy: { code: SECRET } });
  const link = net.link('mercy');
  await link.connect();
  await link.pair(code(SECRET), `${'x'.repeat(39)}😀 and more`);
  expect([...net.pcs.mercy.devices.values()].map(({ label }) => label)).toEqual([`${'x'.repeat(39)}😀`]);
});

test('a wrong code says what the PC says, and the device stays unknown', async () => {
  const net = await fakeNet({ mercy: { code: SECRET } });
  const link = net.link('mercy');
  await link.connect();
  await expect(link.pair(code(new Uint8Array(16)), 'x')).rejects.toMatchObject({ msg: 'wrong code, 2 tries left' });
  expect(await net.keyring.pairing(link.pc.host)).toBeNull();
});

test('a PC with another key than the pinned one gets no PIN', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  net.pcs.mercy.root = await makeRootKey();
  await link.connect();
  expect(link.get()).toMatchObject({ state: 'unpaired', refusal: { code: 'key_changed' }, ready: null });
  await expect(link.unlock({ pin: utf8('246813') })).rejects.toMatchObject({ code: 'offline' });
});

test('a PC that speaks another version gets nothing, and the page says who is behind', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  tamper(net.pcs.mercy, (text) => text.replace('"hello","v":1', '"hello","v":2'));
  await link.connect();
  expect(link.get()).toMatchObject({ state: 'offline', outdated: 'app' });
  expect(net.pcs.mercy.heard).toEqual([]);
});

test('another PC under the address of this one gets nothing', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  tamper(net.pcs.mercy, (text) => text.replace('"host":"pc.docketrun.in"', '"host":"pc-girni.docketrun.in"'));
  await link.connect();
  expect(link.get().state).toBe('offline');
  expect(net.pcs.mercy.heard).toEqual([]);
});

test('a key that somebody put in between while pairing is not taken', async () => {
  const net = await fakeNet({ mercy: { code: SECRET } });
  const other = b64u((await makeRootKey()).pub);
  tamper(net.pcs.mercy, (text) => text.replace(/("paired".*"root_pub":")[^"]+/, `$1${other}`));
  const link = net.link('mercy');
  await link.connect();
  await expect(link.pair(code(SECRET), 'x')).rejects.toMatchObject({ code: 'refused', msg: expect.stringMatching(/did not come from mercy/) });
  expect(await net.keyring.pairing(link.pc.host)).toBeNull();
});

test('connects a browser by its number, also after the page was loaded anew', async () => {
  const net = await fakeNet({}, 'web');
  const first = net.link('mercy');
  await first.connect();
  await first.askByNumber({ browser: 'chrome', os: 'windows', own: true });
  expect(first.get().number?.number).toBe(net.pcs.mercy.waiting!.number);
  net.pcs.mercy.drop();
  const again = net.link('mercy');           // the page after a reload: the same keys, a new link
  const events: LinkEvent[] = [];
  again.on((event) => events.push(event));
  await again.connect();
  expect(again.get().number).toMatchObject({ number: first.get().number!.number, state: 'waiting' });
  await vi.waitFor(() => expect(net.pcs.mercy.clients.size).toBeGreaterThan(0));
  await vi.waitFor(async () => { await net.pcs.mercy.waiting!.answer(true); await until(again, 'ready'); }, { timeout: 3000 });
  expect(again.get()).toMatchObject({ unlocked: true, number: null });
  await vi.waitFor(() => expect(events).toContainEqual({ type: 'connected', own: true }));
});

test('"Only for today" leaves nothing behind for the next page', async () => {
  const net = await fakeNet({}, 'web');
  const link = net.link('mercy');
  await link.connect();
  await link.askByNumber({ browser: 'chrome', os: 'windows', own: false });
  await net.pcs.mercy.waiting!.answer(true);
  await until(link, 'ready');
  expect(sessionStorage.length).toBe(0);
  expect(await net.keyring.pairing(link.pc.host)).not.toBeNull();        // this page may come back after a lost connection
  expect(await new Keyring(net.store).pairing(link.pc.host)).toBeNull();
  expect(await net.store.get('device')).toBeUndefined();
});

test('comes back by itself, and asks again for what is on view', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const live = link.topic('live');
  live.subscribe(() => {});
  await vi.waitFor(() => expect(live.get()).toMatchObject({ stale: false, data: { cpu: { pct: 12 } } }));
  net.pcs.mercy.online = false;
  net.pcs.mercy.drop();
  await until(link, 'offline');
  expect(live.get()).toMatchObject({ stale: true, data: { cpu: { pct: 12 } } });
  net.pcs.mercy.online = true;
  window.dispatchEvent(new Event('online'));
  await until(link, 'ready');
  await vi.waitFor(() => expect(live.get().stale).toBe(false));
});

test('an error is never a skeleton for ever: neither as the first answer of a topic nor as a later one', async () => {
  const net = await fakeNet({ mercy: { topics: { sessions: { rows: [] } } } });
  const link = await paired(net, 'mercy', false);
  await link.connect();
  const terms = link.topic('terms');
  terms.subscribe(() => {});
  await vi.waitFor(() => expect(terms.get().error?.code).toBe('locked'));
  const sessions = link.topic('sessions');
  sessions.subscribe(() => {});
  await vi.waitFor(() => expect(sessions.get().stale).toBe(false));
  const { id } = net.pcs.mercy.heard.find((message) => message.t === 'sub' && message.topic === 'sessions');
  net.pcs.mercy.send({ t: 'res', id, ok: false, code: 'failed', msg: 'loginctl did not answer' });
  await vi.waitFor(() => expect(sessions.get()).toMatchObject({ stale: true, data: { rows: [] }, error: { msg: 'loginctl did not answer' } }));
  net.pcs.mercy.send({ t: 'ev', id, data: { rows: [1] } });
  await vi.waitFor(() => expect(sessions.get()).toMatchObject({ stale: false, error: null, data: { rows: [1] } }));
});

test('a change of the network can be kept only over a socket that was opened after it; any other over the present one', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  net.pcs.mercy.change({ ...change, id: 'agent', net: false, state: 'pending', keep_act: 'change.keep' });
  await vi.waitFor(() => expect(link.get().changes).toHaveLength(1));
  expect(net.opened).toHaveLength(1);
  net.pcs.mercy.change({ ...change, state: 'pending' });
  await vi.waitFor(() => expect(net.opened).toHaveLength(2));
  await until(link, 'ready');
  await vi.waitFor(() => expect(link.get().changes.map(({ id }) => id).sort()).toEqual(['agent', 'c1']));
  await new Promise((done) => { setTimeout(done, 60); });
  expect(net.opened).toHaveLength(2);        // and not again and again
});

test('signed actions stay in order, also when a small one is signed faster than the large one before it', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  await Promise.all(Array.from({ length: 12 }, (_, i) => link.root('vpc.devices.rename', { device: String(i), label: 'x'.repeat(i % 3 ? 1 : 600_000) })));
  expect(net.pcs.mercy.ran.map(({ args }) => args.device)).toEqual(Array.from({ length: 12 }, (_, i) => String(i)));
});

test('what is too long for one message is said before it is sent', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const heard = net.pcs.mercy.heard.length;
  await expect(link.request('files.write', { text: 'ä'.repeat(2.2 * 1024 * 1024) })).rejects.toMatchObject({ code: 'bad_args', msg: expect.stringMatching(/too long/) });
  expect(net.pcs.mercy.heard).toHaveLength(heard);
});

test('a lock ends the unlock at once and says so', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  const events: LinkEvent[] = [];
  link.on((event) => events.push(event));
  await link.connect();
  net.pcs.mercy.lock('idle');
  await vi.waitFor(() => expect(link.get()).toMatchObject({ unlocked: false, state: 'ready' }));       // in Telegram looking goes on
  expect(events).toEqual([{ type: 'locked', reason: 'idle' }]);
});

test('a PC that took this device off its list: the key for it and the unsaved texts of its files are gone, those of the other PC stay', async () => {
  const deleteDatabase = vi.fn();
  vi.stubGlobal('indexedDB', { deleteDatabase });
  const net = await fakeNet();
  const [mercy] = [await paired(net, 'mercy'), await paired(net, 'girni')];
  net.pcs.mercy.devices.clear();
  await mercy.connect();
  expect(mercy.get()).toMatchObject({ state: 'unpaired', refusal: { code: 'unknown_device' } });
  await vi.waitFor(async () => expect(await net.keyring.pairing(net.pcs.mercy.pc.host)).toBeNull());
  expect(await net.keyring.pairing(net.pcs.girni.pc.host)).not.toBeNull();
  expect(deleteDatabase.mock.calls).toEqual([['vpc-drafts-mercy']]);
});

test('a lock or a door that is closed for now takes nothing away', async () => {
  const deleteDatabase = vi.fn();
  vi.stubGlobal('indexedDB', { deleteDatabase });
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  net.pcs.mercy.lock('idle');
  net.pcs.mercy.send({ t: 'refused', code: 'door_closed', msg: '' });
  await until(link, 'unpaired');
  expect(await net.keyring.pairing(link.pc.host)).not.toBeNull();
  expect(deleteDatabase).not.toHaveBeenCalled();
});

test('a question of the PC stands until the PC says that it is done', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  net.pcs.mercy.send({ t: 'ask', ask: { id: 'a1', kind: 'confirm', device: 'AA', name: 'Headset', value: '482911' } });
  await vi.waitFor(() => expect(link.get().ask).toMatchObject({ id: 'a1', value: '482911' }));
  net.pcs.mercy.send({ t: 'ask', ask: { id: 'a1', kind: 'done', device: 'AA', name: 'Headset' } });
  await vi.waitFor(() => expect(link.get().ask).toBeNull());
});

test('the first PIN of a PC is set and unlocks it, and the PC sees both only sealed', async () => {
  const net = await fakeNet({ girni: { pin: null } });
  const link = await paired(net, 'girni', false);
  await link.connect();
  expect(link.get().pinSet).toBe(false);
  await link.setPin(utf8('975310'));
  expect(net.pcs.girni.pin).toBe('975310');
  expect(link.get()).toMatchObject({ unlocked: true, pinSet: true });
  expect(JSON.stringify(net.pcs.girni.heard)).not.toContain('975310');
  expect(b64u(utf8('975310')).length).toBe(8);
});
